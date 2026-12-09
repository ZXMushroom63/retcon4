const RETSERVER_PORT = 1337;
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
                const res = await currentOp;
                currentOp = null;
                await sleep(0);
                if (!res) {
                    this.term.clear();
                    retP2P_startpage();
                }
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
    const runningGames = [...buttonMaps.entries()].filter(ent => ent[1][0].classList.contains("disabled")).map(ent => ent[0]);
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
function lerp(a, b, k) {
    return (b - a) * k + a;
}
let prevTotalBytes = 0;
let prevTime = 0;
let avgSpeedBytes = 0;
let contentLength = 1;
globalThis.MONITOR_DOWNLOADS = function (totalBytes, _contentLength) {
    const now = Date.now();
    contentLength = _contentLength;
    if (prevTime === 0) {
        prevTotalBytes = totalBytes;
        prevTime = now;
        return;
    }

    const deltaTime = (now - prevTime) / 1000;

    if (deltaTime <= 0) {
        return;
    };

    const deltaBytes = totalBytes - prevTotalBytes;
    const currentSpeed = Math.max(0, deltaBytes / deltaTime);

    avgSpeedBytes = isFinite(avgSpeedBytes) && avgSpeedBytes > 0
        ? lerp(avgSpeedBytes, currentSpeed, 0.7)
        : currentSpeed;

    prevTotalBytes = totalBytes;
    prevTime = now;
};
let downloadAnimator = null;
RETP2P_OPERATORS["download"] = async function retP2P_download(retp2p, ip, downloadTarget) {
    const term = retp2p.term;
    const rl = retp2p.readline;
    const exp = ip || (await rl.read('insert retcon4 repo IP: ')).trim();
    if (downloadTarget) {
        term.writeln("");
        term.writeln("");
        term.writeln("");
        downloadAnimator = setInterval(() => {
            term.write('\x1b[1A\x1b[2K\r');
            term.write('\x1b[1A\x1b[2K\r');
            term.write('\x1b[1A\x1b[2K\r');
            term.writeln(`speed: ${(Math.floor(avgSpeedBytes)/(1024**2)).toFixed(3)} MiB/s`);
            term.writeln(`progress: ${(prevTotalBytes/(1024**2)).toFixed(3)} MiB out of ${(contentLength/(1024**2)).toFixed(3)} MiB`);
            term.writeln(`percentage: ${(prevTotalBytes/contentLength*100).toFixed(2)}%`);
        }, 1000);
        try {
            const res = await window.pywebview.api.download(exp, RETSERVER_PORT, "/" + downloadTarget, downloadTarget);
        } catch (error) {

        }
        clearInterval(downloadAnimator);
        term.writeln("done!");
        await sleep(250);
        return;
    }
    let results = [];
    try {
        results = (await window.pywebview.api.fetch_text(exp, RETSERVER_PORT, "/rtc-check-list")).split("\n");
    } catch (error) {
        return;
    }
    term.writeln(`\x1b]8;;home\x07[(exit)]\x1b]8;;\x07`)
    term.writeln("");
    term.writeln("Listed for download: ");
    console.log(results);
    for (let result of results) {
        if (result.includes(":") || !result) {
            continue;
        }
        const parts = result.split("/");
        term.writeln(`\x1b]8;;download:${exp}:${result}\x07${parts[parts.length - 1]}\x1b]8;;\x07`)
    }

    BLOCKING = [];
    return true; //sticky
}
RETP2P_OPERATORS["serverhost"] = async function retP2P_serverhost(retp2p) {
    const term = retp2p.term;
    const rl = retp2p.readline;
    term.writeln(`> serverhost`);
    await sleep(50);
    term.writeln(`sharing all files in ./server-public`);
    term.writeln(`  they are safe to delete.`);
    await sleep(50);
    await window.pywebview.api.start_netsvc(RETSERVER_PORT);
    while (true) {
        const exp = await rl.read(`'exit' or 'background'] `);
        if (exp.toLowerCase().trim() === "exit") {
            break;
        } else if (exp.toLowerCase().trim() === "background") {
            BLOCKING = [];
            return;
        } else {
            term.write('\x1b[1A\x1b[2K\r');
        }
    }
    await window.pywebview.api.stop_netsvc();
    BLOCKING = [];
}
RETP2P_OPERATORS["home"] = async () => retP2P_startpage();
function retP2P_startpage() {
    const rl = document.querySelector("#retcli").readline;
    const term = document.querySelector("#retcli").term;
    term.writeln('█▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀█');
    term.writeln('█ retcon4 terminal █');
    term.writeln('█▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄█');
    term.writeln('(press ~ to exit!)');
    term.writeln('');
    term.writeln('█▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀█');
    term.writeln('█  AVAILABLE COMMANDS: (click to run, or type)   █');
    term.writeln(`█  \x1b]8;;download\x07download\x1b]8;;\x07                                      █`);
    term.writeln(`█  \x1b]8;;serverhost\x07serverhost\x1b]8;;\x07                                    █`);
    term.writeln('█▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄█');
}
document.querySelector("#uplink_btn").addEventListener("click", () => {
    toggle_terminal();
});