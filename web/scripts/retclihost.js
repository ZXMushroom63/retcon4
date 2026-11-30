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
            activate: (event, text) => {
                console.log(text);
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
function toggle_terminal() {
    if (!inited) {
        inited = true;
        command_loop();
    }
    if (document.documentElement.classList.contains("in_terminal")) {
        document.documentElement.classList.remove("in_terminal");
        clearTimeout(conTimeout);
        conTimeout = setTimeout(() => {
            document.querySelector("#retcli").style.visibility = "hidden";
        }, 200);
        return;
    }
    clearTimeout(conTimeout);
    document.querySelector("#retcli").style.visibility = "visible";
    document.documentElement.classList.add("in_terminal");
    document.querySelector("#retcli").term.focus();
}
addEventListener("keydown", (e) => {
    if (e.key === "`") {
        toggle_terminal();
        e.stopImmediatePropagation();
        e.stopPropagation();
        e.preventDefault();
    }
}, true);
async function command_loop() {
    const rl = document.querySelector("#retcli").readline;
    const term = document.querySelector("#retcli").term;
    term.writeln('██████████████████████');
    term.writeln('██ retcon4 terminal ██');
    term.writeln('██████████████████████');
    term.writeln('██ AVAILABLE COMMANDS: (click to run, or type)');
    term.writeln(`██ \x1b]8;;download\x07download\x1b]8;;\x07`);
    term.writeln(`██ \x1b]8;;serverhost\x07serverhost\x1b]8;;\x07`);
    while (true) {
        const exp = await rl.read('+ ');
        rl.println('You entered: ' + exp);
    }
}
document.querySelector("#uplink_btn").addEventListener("click", () => {
    toggle_terminal();
});