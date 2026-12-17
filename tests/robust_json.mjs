/*
 * robust_json.mjs - resilient results-file writer for the Mesen test scripts.
 *
 * An external process on this host (indexer / AV / a file previewer) can hold
 * a results JSON mapped open, which makes a plain fs.writeFileSync fail with
 *   UNKNOWN: unknown error, open '...': The requested operation cannot be
 *   performed on a file with a user-mapped section open
 * (observed 2026-12-17 on tests/data/nes_gameplay.json; the same fallback is
 * used by tests/nes_title_pixels.mjs).  This helper retries the direct write,
 * then writes a temp file and swaps it in - moving a stale destination aside
 * if it cannot be replaced in place - and finally gives up cleanly with
 * { ok: false } so the test can print a WARN without throwing away its
 * check results.  Only the results file is affected; the checks themselves
 * never depend on it.
 */
import fs from 'node:fs';

function sleepSync(ms) {
    try {
        Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
    } catch (e) {
        /* Atomics.wait unavailable: just spin briefly */
        const t = Date.now(); while (Date.now() - t < ms) { /* spin */ }
    }
}

/* Write `text` to `file` (creating parent dirs).  Returns
 * { ok: true, mode: 'direct' | 'temp+rename' | 'temp+replace' }
 * or { ok: false, error }.  Never throws. */
export function writeJsonRobust(file, text, attempts = 6) {
    let err = null;
    for (let attempt = 1; attempt <= attempts; attempt++) {
        try {
            fs.writeFileSync(file, text);
            return { ok: true, mode: 'direct' };
        } catch (e) {
            err = e;
            sleepSync(150 * attempt);
        }
    }
    const tmp = file + '.tmp';
    try {
        fs.writeFileSync(tmp, text);
    } catch (e) {
        return { ok: false, error: e };
    }
    try {
        fs.renameSync(tmp, file);
        return { ok: true, mode: 'temp+rename' };
    } catch (e2) {
        const bak = file + '.stale';
        try { fs.renameSync(file, bak); } catch (e3) { /* ignore */ }
        try {
            fs.renameSync(tmp, file);
            try { fs.unlinkSync(bak); } catch (e4) { /* ignore */ }
            return { ok: true, mode: 'temp+replace' };
        } catch (e5) {
            try { fs.unlinkSync(tmp); } catch (e6) { /* ignore */ }
            try { if (!fs.existsSync(file) && fs.existsSync(bak)) fs.renameSync(bak, file); } catch (e7) { /* ignore */ }
            return { ok: false, error: e5 };
        }
    }
}

/* Convenience: write JSON with the same fallback; prints a clean WARN line and
 * returns false when the file could not be written (never throws). */
export function writeJsonFileRobust(file, value, label) {
    const text = JSON.stringify(value, null, 1) + '\n';
    const w = writeJsonRobust(file, text);
    if (!w.ok) {
        console.log(`WARN  could not write ${label || file}: ${w.error && w.error.message}`);
    } else if (w.mode !== 'direct') {
        console.log(`note  ${label || file} written via ${w.mode}`);
    }
    return w.ok;
}
