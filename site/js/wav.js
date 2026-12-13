/* AudioBuffer → 16-bit PCM WAV Blob. Used for uploads (trimmed to the clip limit) and for the VAE's output. */
(function () {
  'use strict';

  function toInt16(x) {
    const s = Math.max(-1, Math.min(1, x));
    return s < 0 ? s * 0x8000 : s * 0x7fff;
  }

  function toWav(buffer) {
    const ch = buffer.numberOfChannels, rate = buffer.sampleRate, n = buffer.length;
    const bytes = n * ch * 2;
    const out = new DataView(new ArrayBuffer(44 + bytes));
    const str = (o, s) => { for (let i = 0; i < s.length; i++) out.setUint8(o + i, s.charCodeAt(i)); };
    str(0, 'RIFF'); out.setUint32(4, 36 + bytes, true); str(8, 'WAVE');
    str(12, 'fmt '); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, ch, true);
    out.setUint32(24, rate, true); out.setUint32(28, rate * ch * 2, true); out.setUint16(32, ch * 2, true); out.setUint16(34, 16, true);
    str(36, 'data'); out.setUint32(40, bytes, true);
    const data = [];
    for (let c = 0; c < ch; c++) data.push(buffer.getChannelData(c));
    let o = 44;
    for (let i = 0; i < n; i++) for (let c = 0; c < ch; c++, o += 2) out.setInt16(o, toInt16(data[c][i]), true);
    return new Blob([out], { type: 'audio/wav' });
  }

  window.MSWav = { toWav };
})();
