/** Measures how loud a voice is, from 0 to 1, so the face can move with it. */
export function measureLoudness(audio: AudioContext, track: MediaStreamTrack) {
  const source = audio.createMediaStreamSource(new MediaStream([track]));
  const analyser = audio.createAnalyser();
  analyser.fftSize = 512;
  source.connect(analyser);
  const wave = new Float32Array(analyser.fftSize);

  return () => {
    analyser.getFloatTimeDomainData(wave);
    const power = wave.reduce((sum, v) => sum + v * v, 0) / wave.length;
    return Math.min(1, (Math.sqrt(power) * 7) ** 0.7);
  };
}
