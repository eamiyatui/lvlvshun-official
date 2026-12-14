(() => {
  // Keep the established management bookmark separate from the public page.
  if (new URLSearchParams(window.location.search).get("usage") === "1") {
    window.location.replace("/official/usage/");
    return;
  }
  const video = document.querySelector("#showcase-video");
  const playButton = document.querySelector("#showcase-play");
  const videoError = document.querySelector("#showcase-error");
  if (video && playButton && videoError) {
    const icon = playButton.querySelector("[data-play-icon]");
    video.defaultPlaybackRate = 0.75;
    video.playbackRate = 0.75;
    playButton.hidden = false;
    function showPlayLabel(text) {
      playButton.setAttribute("aria-label", text);
      playButton.classList.remove("is-playing");
      icon.textContent = "▶";
    }
    function playbackFailed() {
      videoError.hidden = false;
      showPlayLabel("重新播放");
    }
    playButton.addEventListener("click", async () => {
      if (!video.paused && !video.ended) {
        video.pause();
        return;
      }
      videoError.hidden = true;
      playButton.classList.add("is-playing");
      try {
        if (video.error) video.load();
        if (video.ended) video.currentTime = 0;
        await video.play();
      } catch {
        playbackFailed();
      }
    });
    video.addEventListener("playing", () => {
      playButton.setAttribute("aria-label", "暂停演示");
      playButton.classList.add("is-playing");
      icon.textContent = "Ⅱ";
      videoError.hidden = true;
    });
    video.addEventListener("pause", () => showPlayLabel(video.error || !videoError.hidden ? "重新播放" : video.ended ? "再看一次" : "继续播放"));
    video.addEventListener("ended", () => showPlayLabel("再看一次"));
    video.addEventListener("error", playbackFailed);
  }
  const toast = document.querySelector("#toast");
  let timer;
  function announce(message) {
    toast.textContent = message;
    toast.classList.add("visible");
    window.clearTimeout(timer);
    timer = window.setTimeout(() => toast.classList.remove("visible"), 2800);
  }
  async function copy(value) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(value);
        return;
      }
    } catch { /* Permission denied: try the user-initiated legacy copy. */ }
    const active = document.activeElement;
    const input = document.createElement("textarea");
    input.value = value;
    input.readOnly = true;
    input.style.cssText = "position:fixed;top:0;left:-9999px;opacity:0";
    document.body.append(input);
    let copied = false;
    try {
      input.select();
      copied = document.execCommand("copy");
    } finally {
      input.remove();
      if (active instanceof HTMLElement) active.focus({ preventScroll: true });
    }
    if (!copied) throw new Error("copy unavailable");
  }
  for (const button of document.querySelectorAll("[data-copy]")) {
    button.addEventListener("click", async () => {
      try {
        await copy(button.dataset.copy);
        announce(button.dataset.copyLabel + "已复制");
      } catch {
        announce("复制未成功，请手动复制：" + button.dataset.copy);
      }
    });
  }
})();
