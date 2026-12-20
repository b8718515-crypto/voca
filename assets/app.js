// 엘보카 듣기 페이지: 전체 듣기(회차 MP3 1개) + 단어 하나 듣기(단어별 MP3)
(function () {
  var D = window.DATA;
  var all = document.getElementById('all');
  var one = document.getElementById('one');
  var btn = document.getElementById('play');
  var bar = document.getElementById('bar');
  var pos = document.getElementById('pos');
  var items = Array.prototype.slice.call(document.querySelectorAll('#words li'));
  var total = D.cues.length;
  var cur = -1;
  var rate = 1;
  var seekTo = null;      // 단어를 눌러 둔 자리 (▶ 누르면 거기서부터)
  var autoScroll = true;  // 직접 스크롤하는 동안은 자동으로 따라가지 않음
  var scrollTimer = null;

  function indexAt(t) {
    var i = -1;
    for (var k = 0; k < total; k++) {
      if (D.cues[k].s <= t + 0.05) i = k; else break;
    }
    return i;
  }

  function mark(i, follow) {
    if (i !== cur) {
      if (cur >= 0) items[cur].classList.remove('now');
      cur = i;
      if (i >= 0) {
        items[i].classList.add('now');
        if (follow && autoScroll) items[i].scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
    }
    pos.textContent = Math.max(i + 1, 0) + ' / ' + total;
  }

  function label() {
    if (!all.paused) { btn.textContent = '❚❚ 잠깐 멈춤'; btn.classList.add('on'); return; }
    btn.classList.remove('on');
    if (all.ended) btn.textContent = '↻ 처음부터 다시 듣기';
    else if (all.currentTime > 0.5 || seekTo !== null) btn.textContent = '▶ 이어서 듣기';
    else btn.textContent = '▶ 전체 듣기';
  }

  btn.addEventListener('click', function () {
    one.pause();
    if (!all.paused) { all.pause(); return; }
    if (all.ended) { all.currentTime = 0; seekTo = null; }
    all.playbackRate = rate;
    var p = all.play();
    var afterStart = function () {
      if (seekTo !== null) {
        if (Math.abs(all.currentTime - seekTo) > 0.4) all.currentTime = seekTo;
        seekTo = null;
      }
    };
    if (p && p.then) p.then(afterStart).catch(function () {}); else afterStart();
  });

  all.addEventListener('play', label);
  all.addEventListener('pause', label);
  all.addEventListener('ended', function () { mark(total - 1, false); label(); });
  all.addEventListener('timeupdate', function () {
    var d = all.duration || D.duration;
    bar.style.width = Math.min(100, 100 * all.currentTime / d) + '%';
    if (!all.paused) mark(indexAt(all.currentTime), true);
  });

  items.forEach(function (li, i) {
    li.querySelector('button').addEventListener('click', function () {
      all.pause();
      seekTo = D.cues[i].s;
      try { all.currentTime = seekTo; } catch (e) { /* 아직 안 불러왔으면 ▶ 때 옮김 */ }
      mark(i, false);
      label();
      var n = D.cues[i].n;
      one.src = 'w/' + (n < 10 ? '0' + n : n) + '.mp3';
      one.playbackRate = rate;
      var p = one.play();
      if (p && p.catch) p.catch(function () {});
    });
  });

  Array.prototype.forEach.call(document.querySelectorAll('.speed button'), function (b) {
    b.addEventListener('click', function () {
      rate = parseFloat(b.getAttribute('data-rate'));
      all.playbackRate = rate;
      one.playbackRate = rate;
      Array.prototype.forEach.call(document.querySelectorAll('.speed button'), function (x) {
        x.classList.toggle('on', x === b);
      });
    });
  });

  ['touchmove', 'wheel'].forEach(function (ev) {
    window.addEventListener(ev, function () {
      autoScroll = false;
      clearTimeout(scrollTimer);
      scrollTimer = setTimeout(function () { autoScroll = true; }, 4000);
    }, { passive: true });
  });

  if ('mediaSession' in navigator && window.MediaMetadata) {
    navigator.mediaSession.metadata = new MediaMetadata({ title: D.title, artist: '엘영어학원', album: '엘보카' });
  }
})();
