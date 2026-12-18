let retconVolume = 0;

const r4s_ctx = new AudioContext({
    sampleRate: 44100,
    channelCount: 2
});

const r4s_gain = r4s_ctx.createGain();
r4s_gain.gain.setValueAtTime(0, 0);


const r4s_bitcrunch = 1;
const r4s_reverb = r4s_ctx.createConvolver();
const buffer = r4s_ctx.createBuffer(2, 44100 * 6, 44100);
[0, 1].forEach(n => {
    const buf = buffer.getChannelData(n);
    buf.forEach((n, i) => {
        if (i % r4s_bitcrunch !== 0) {
            return;
        }
        const t = i / 44100;
        const val = 1.5 * (Math.random() - 0.5) * Math.exp(-t * 2);
        for (let j = 0; j < r4s_bitcrunch; j++) {
            buf[i + j] = val;
        }
    });
    console.log(buf);
});
r4s_reverb.buffer = buffer;
r4s_reverb.connect(r4s_ctx.destination);

r4s_gain.connect(r4s_reverb);
r4s_gain.connect(r4s_ctx.destination);

const r4s_panner = r4s_ctx.createPanner();
r4s_panner.panningModel = "HRTF";
r4s_panner.distanceModel = "linear";
r4s_panner.positionZ.setValueAtTime(1, 0);
r4s_panner.connect(r4s_gain);

function lerp(a, b, k) {
    return (b - a) * k + a;
}
const impulseDur = 0.25;
const impulse = r4s_ctx.createBuffer(1, impulseDur * 44100, 44100);
const impF32 = impulse.getChannelData(0);
impF32.forEach((n, i) => {
    if (i % r4s_bitcrunch !== 0) {
        return;
    }
    const val = lerp((Math.random() - 0.5) * 2 * Math.pow((1 - (i) / (impulseDur * 44100)), 39), isFinite(impF32[i - 1]) ? impF32[i - 1] : 0, 0.9);
    for (let j = 0; j < r4s_bitcrunch; j++) {
        impF32[i + j] = val;
    }
});

let repeat_combo = 0;
addEventListener("keydown", (e) => {
    if (e.repeat) {
        repeat_combo += Math.sign(repeat_combo) || 1;
    } else {
        repeat_combo = 0;
    }
    triggerSfx(e);
    
}, true);
function triggerSfx(e) {
    r4s_ctx.resume();
    const bsource = r4s_ctx.createBufferSource();
    if (Math.abs(repeat_combo) > 6) {
        repeat_combo = -Math.sign(repeat_combo);
    }
    bsource.playbackRate.setValueAtTime(0.05 * repeat_combo + lerp(0.8, 1.1, Math.random()), 0);
    bsource.buffer = impulse;
    bsource.onended = () => {
        bsource.disconnect();
        console.log("buffer source finished");
    }
    bsource.connect(r4s_gain); //r4s_panner
    bsource.start(r4s_ctx.currentTime);
    console.log("buffer source queued");
    r4s_gain.gain.setValueAtTime(retconVolume * 0.65 * (e.repeat ? 0.7 : 1), 0);
    // the panner code makes me deeply uncomfortable :p
    // r4s_panner.positionX.setTargetAtTime(lerp(-3, 3, Math.random()), r4s_ctx.currentTime, 0.05);
    // r4s_panner.positionZ.setTargetAtTime(lerp(-3, 3, Math.random()), r4s_ctx.currentTime, 0.05);
    // r4s_panner.positionY.setTargetAtTime(lerp(-3, 3, Math.random()), r4s_ctx.currentTime, 0.05);
}

addEventListener("click", () => {
    r4s_ctx.resume();
});

addEventListener("mousedown", (e) => {
    repeat_combo = 0;
    triggerSfx(e);
});