// Keep the checked answer in this frame. Playing or stopping it has no server cost.
function answerPlayer(note) {
  const synth = window.speechSynthesis;
  const play = document.getElementById("cth-play");
  const stop = document.getElementById("cth-stop-audio");
  let answer = "", played = null, current = null, recording = false;

  function controls() {
    play.hidden = !synth || !answer || recording || !!current;
    stop.hidden = !current;
  }
  function cancel() {
    if (current) {
      current = null;
      synth.cancel();
    }
    controls();
  }
  function speak() {
    if (!synth || !answer || recording) return;
    cancel();
    note.textContent = "";
    const utterance = new SpeechSynthesisUtterance(answer);
    current = utterance;
    controls();
    utterance.onend = utterance.onerror = (event) => {
      if (current !== utterance) return;
      current = null;
      controls();
      if (event.error) note.textContent = "Audio could not start. Press Replay answer or read below.";
    };
    synth.speak(utterance);
  }
  play.onclick = speak;
  stop.onclick = cancel;
  return {
    cancel,
    listening(value) {
      recording = value;
      if (value) cancel();
      controls();
    },
    render(text, id) {
      if (text !== answer) cancel();
      answer = text;
      controls();
      if (id && id !== played) {
        played = id;
        speak();
      }
    }
  };
}
