HTMLElement.prototype.get_value = function () {
    if (this instanceof HTMLCanvasElement) {
        return this._cachedvalue || "";
    }
    if (this instanceof HTMLTextAreaElement) {
        return this.value;
    }
    if (this instanceof HTMLInputElement) {
        const type = this.getAttribute("type");
        if (type === "checkbox") {
            return this.checked;
        } else if (type === "number") {
            return this.valueAsNumber;
        } else {
            return "" + this.value;
        }
    }
    if (this instanceof HTMLSelectElement) {
        return this.value;
    }
    return "";
}

HTMLCanvasElement.prototype.request_load_steampfp = function (x) {
    const ctx = this.getContext("2d");
    const f = document.createElement("input");
    f.type = "file";
    f.accept = "image/*";
    f.addEventListener("input", ()=>{
        if (!f.files[0]) {
            return;
        }
        const im = new Image();
        const objUrl = URL.createObjectURL(f.files[0]);
        im.addEventListener("load", ()=>{
            ctx.drawImage(im, 0, 0, 184, 184);
            this.set_value(this.toDataURL("image/jpeg", 0.8));
            const im_preview = new Image();
            im_preview.addEventListener("load", ()=>{
                ctx.drawImage(im_preview, 0, 0, 184, 184);
            });
            im_preview.src = this.get_value();
            URL.revokeObjectURL(objUrl);
            if (this.onblur) {
                this.onblur(null);
            }
        });
        im.src = objUrl;
    });
    f.click();
}

HTMLElement.prototype.set_value = function (x) {
    if (this instanceof HTMLCanvasElement) {
        const ctx = this.getContext("2d");
        const im_preview = new Image();
        im_preview.addEventListener("load", ()=>{
            ctx.clearRect(0, 0, 184, 184);
            ctx.drawImage(im_preview, 0, 0, 184, 184);
        });
        im_preview.src = x;
        this._cachedvalue = x;
    }
    if (this instanceof HTMLTextAreaElement) {
        this.value = x;
    }
    if (this instanceof HTMLInputElement) {
        if (this.getAttribute("type") === "checkbox") {
            this.checked = x;
        } else {
            this.value = x;
        }
    }
    if (this instanceof HTMLSelectElement) {
        this.value = x;
    }
}

const registered_frags = [document];
function selectOne(sel) {
    for (frag of registered_frags) {
        const res = frag.querySelector(sel);
        if (res) {
            return res;
        }
    }
    return null;
}
function selectAll(sel) {
    const out = [];
    for (frag of registered_frags) {
        out.concat([...frag.querySelectorAll(sel)])
    }
    return out;
}