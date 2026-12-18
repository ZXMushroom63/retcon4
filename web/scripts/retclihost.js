const RETSERVER_PORT = 1337;
const RETP2P_OPMAP = {};
class XtermElement extends HTMLElement {
    constructor() {
        super();
        this.shadow = this.attachShadow({ mode: 'open' });
    }

    connectedCallback() {
        const xtermStyle = document.createElement('link');
        xtermStyle.rel = 'stylesheet';
        xtermStyle.href = 'web/xterm/xterm.min.css';
        this.shadow.appendChild(xtermStyle);

        const extraStyle = document.createElement('link');
        extraStyle.rel = 'stylesheet';
        extraStyle.href = 'web/xterm/extra.css';
        this.shadow.appendChild(extraStyle);

        this.container = document.createElement('div');
        this.container.style.width = '100%';
        this.container.style.height = '100%';
        this.shadow.appendChild(this.container);

        this.term = new Terminal({
            fontFamily: 'monospace',
            fontSize: 18,
            lineHeight: 1.0,
            letterSpacing: 0,
            theme: {
                background: "rgba(0,0,0,0)"
            }
        });

        this.fitAddon = new FitAddon.FitAddon();
        this.term.loadAddon(this.fitAddon);

        this.readline = new XtermReadline.Readline();
        this.term.loadAddon(this.readline);

        this.term.options.linkHandler = {
            activate: async (event, text) => {
                if (RETP2P_OPMAP[text]) {
                    return;
                }
                RETP2P_OPMAP[text] = window.pywebview.api.pt1_command_handler(text);
                await RETP2P_OPMAP[text];
                delete RETP2P_OPMAP[text];
            },
            allowNonHttpProtocols: true
        };

        document.fonts.ready.then(() => {
            this.term.open(this.container);
        });

        this.resizeObserver = new ResizeObserver(() => {
            this.fitAddon.fit();
        });
        this.resizeObserver.observe(this);
    }

    disconnectedCallback() {
        if (this.resizeObserver) {
            this.resizeObserver.disconnect();
        }
        if (this.term) {
            this.term.dispose();
        }
    }
}

customElements.define('xterm-terminal', XtermElement);
var conTimeout = null;
var inited = false;
function close_terminal() {
    if (document.documentElement.classList.contains("in_terminal")) {
        document.documentElement.classList.remove("in_terminal");
        clearTimeout(conTimeout);
        conTimeout = setTimeout(() => {
            document.querySelector("#retcli").style.visibility = "hidden";
            document.querySelector("#retcli").blur();
        }, 200);
    }
}
function toggle_terminal() {
    if (!inited) {
        inited = true;
        startpage();
    }
    if (document.documentElement.classList.contains("in_terminal")) {
        close_terminal();
        return;
    }
    clearTimeout(conTimeout);
    document.querySelector("#retcli").style.visibility = "visible";
    document.documentElement.classList.add("in_terminal");
    document.querySelector("#retcli").term.focus();
}
document.querySelector("#uplink_btn").addEventListener("click", ()=>{
    toggle_terminal();
});
addEventListener("keydown", (e) => {
    if (e.key === "`") {
        toggle_terminal();
        e.stopImmediatePropagation();
        e.stopPropagation();
        e.preventDefault();
    }
    if (e.key === "Escape") {
        close_terminal();
    }
}, true);
async function startpage() {
    const rl = document.querySelector("#retcli").readline;
    const term = document.querySelector("#retcli").term;
    term.writeln('█▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀█');
    term.writeln('█ retcon4 peer-to-peer filesharing █');
    term.writeln('█▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄█');
    term.writeln('(press ~ to toggle this panel!)');
    term.writeln('');
    term.writeln('Requirements: ');
    term.writeln(' - qBittorrent installed');
    term.writeln(' - Select the correct network interface');
    term.writeln(' - VLANfix completed');
    while (true) {
        await rl.read("> Launch? (press enter)\n");
        await sleep(100);
        term.writeln("Using interface: " + ([...document.querySelectorAll("select[data-setting=HostAddress] option")].find(x=>x.value===document.querySelector("select[data-setting=HostAddress]").value)?.innerText || "INVALID INTERFACE."));
        let res = "n";
        try {
            res = await rl.read("> Confirm this is the correct interface [Y/n]\n");
        } catch (error) {
            res = "";
        }
        if (res.toLowerCase()[0] !== "n") {
            break;
        }
    }
    term.writeln('handing control to native backend...');
    await sleep(100);
    globalThis.PT2clear = ()=>term.clear();
    globalThis.PT2write = (x)=>term.write(x);
    globalThis.PT2writeln = (x)=>term.writeln(x);
    window.pywebview.api.start_netsvc();
}