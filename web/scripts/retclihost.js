let currentOp = null;
const RETP2P_OPERATORS = {};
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
                const parts = text.split(":");
                if (currentOp || !RETP2P_OPERATORS[parts[0]]) {
                    return;
                }

                this.term.clear();
                currentOp = RETP2P_OPERATORS[parts[0]](this, ...parts.slice(1));
                await currentOp;
                currentOp = null;
                await sleep(0);
                this.term.clear();
                retP2P_startpage();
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
        retP2P_startpage();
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
function getRunningGames() {
    const runningGames = [...buttonMaps.entries()].filter(ent=>ent[1][0].classList.contains("disabled")).map(ent => ent[0]);
    return runningGames;
}
function checkInvalidRunningGames(badlist) {
    const runningGames = getRunningGames();
    for (const game of runningGames) {
        if (badlist.includes(game)) {
            return true
        }
    }
    return false;
}
RETP2P_OPERATORS["download"] = async function retP2P_download(retp2p) {
    const term = retp2p.term;
    const rl = retp2p.readline;
    const exp = await rl.read('Insert retcon4 repo IP: '); //todo: print options with autodiscovery?

    BLOCKING = ["exampl.json"]; //game that is downloaded
}
RETP2P_OPERATORS["serverhost"] = async function retP2P_serverhost(retp2p) {
    const term = retp2p.term;
    const rl = retp2p.readline;
    term.writeln(`> serverhost`);
    await sleep(50);
    term.writeln(`Building hash tables for games directory... (may take a while!)`);
    term.writeln(`NOTE: DO NOT LAUNCH ANYTHING`);
    term.writeln(`[ null ]`);
    const gamekeys = Object.entries(games).filter(ent => ent[1].Settings.AllowServing || true).map(ent => ent[0]);
    const hashmaps = {};
    if (checkInvalidRunningGames(gamekeys)) {
        return;
    }
    BLOCKING = [...gamekeys];
    for (let i = 0; i < gamekeys.length; i++) {
        const currentKey = gamekeys[i];
        hashmaps[currentKey] = await pywebview.api.build_hashmap(currentKey);
        term.write('\x1b[1A\x1b[2K\r');
        term.writeln(`[ processing map for: ${games[currentKey].Settings.DisplayName}; steamid: ${games[currentKey].AppID || "N/A"} ]`);
        await sleep(500);
    }

    //server exit
    BLOCKING = [];
}
function retP2P_startpage() {
    const rl = document.querySelector("#retcli").readline;
    const term = document.querySelector("#retcli").term;
    term.writeln('█▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀█');
    term.writeln('█ retcon4 terminal █');
    term.writeln('█▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄█');
    term.writeln('');
    term.writeln('█▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀█');
    term.writeln('█  AVAILABLE COMMANDS: (click to run, or type)   █');
    term.writeln(`█  \x1b]8;;download\x07download\x1b]8;;\x07                                      █`);
    term.writeln(`█  \x1b]8;;serverhost\x07serverhost\x1b]8;;\x07                                    █`);
    term.writeln('█▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄█');
    // while (true) {
    //     const exp = await rl.read('+ ');
    //     rl.println('You entered: ' + exp);
    // }
}
document.querySelector("#uplink_btn").addEventListener("click", () => {
    toggle_terminal();
});