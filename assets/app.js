/* The Dispatch. Theme button, search, tags.
   All of it runs in your browser, so whatever you are about to inject, you are injecting
   into yourself. */
(function () {
  'use strict';

  /* light / dark */
  function fadeTheme(apply){
    var root = document.documentElement;
    var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var id = fadeTheme.id = (fadeTheme.id || 0) + 1;
    var swap = function(){ root.classList.add('theme-switching'); apply(); };
    var done = function(){ if(id === fadeTheme.id) root.classList.remove('theme-switching'); };
    if(still || !document.startViewTransition){
      swap();
      requestAnimationFrame(function(){ requestAnimationFrame(done); });
      return;
    }
    var vt = document.startViewTransition(swap);
    vt.ready.catch(function(){});
    vt.finished.then(done, done);
  }
  var toggle = document.getElementById('theme-toggle');
  if (toggle) {
    toggle.addEventListener('click', function () {
      var next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      var apply = function () { document.documentElement.setAttribute('data-theme', next); };
      fadeTheme(apply);
      try { localStorage.setItem('dispatch-theme', next); } catch (e) { /* private mode, fine, forget it */ }
    });
  }

  /* search and tags. More search engine than posts so far, I plan ahead */
  var list = document.getElementById('archive');
  if (!list) return;

  var input = document.getElementById('search');
  var noResults = document.getElementById('no-results');
  var countEl = document.getElementById('entry-count');
  var entries = Array.prototype.slice.call(list.querySelectorAll('.entry'));
  var activeTag = null;

  function haystack(entry) {
    return (entry.getAttribute('data-title') + ' ' +
            entry.getAttribute('data-tags') + ' ' +
            (entry.getAttribute('data-excerpt') || '')).toLowerCase();
  }

  function applyFilter() {
    var q = input ? input.value.trim().toLowerCase() : '';
    var visible = 0;
    entries.forEach(function (entry) {
      var tags = (entry.getAttribute('data-tags') || '').toLowerCase().split('|');
      var tagOk = !activeTag || tags.indexOf(activeTag) !== -1;
      var qOk = !q || haystack(entry).indexOf(q) !== -1;
      var show = tagOk && qOk;
      entry.style.display = show ? '' : 'none';
      if (show) visible++;
    });
    if (noResults) noResults.style.display = visible === 0 ? 'block' : 'none';
    if (countEl) countEl.textContent = String(visible).padStart(2, '0');
  }

  if (input) input.addEventListener('input', applyFilter);

  document.querySelectorAll('[data-tag-filter]').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      e.preventDefault();
      var t = btn.getAttribute('data-tag-filter').toLowerCase();
      activeTag = (activeTag === t) ? null : t;
      document.querySelectorAll('[data-tag-filter]').forEach(function (b) {
        b.classList.toggle('active', activeTag !== null && b.getAttribute('data-tag-filter').toLowerCase() === activeTag);
      });
      applyFilter();
    });
  });
})();

/* entrances, same code as the main site */
(function(){
  'use strict';
  var root = document.documentElement;
  var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if(still || !('IntersectionObserver' in window)){ root.classList.remove('motion-wait'); return; }

  var SELECTORS = [
    '.ticker',
    '.hero-kicker',
    '.hero h1',
    '.hero-lede',
    '.hero-sub',
    '.controls',
    '.archive-meta',
    '.archive .entry',
    '.post-kicker',
    '.post-head h1',
    '.post-head .standfirst',
    '.post-byline',
    '.article > *',
    '.fig-rule',
    '.post-nav',
    '.nf > *'
  ];
  document.querySelectorAll(SELECTORS.join(',')).forEach(function(el){ el.classList.add('rise'); });

  /* things that show up together go one after another, 60ms apart */
  var io = new IntersectionObserver(function(entries){
    entries.filter(function(en){ return en.isIntersecting; })
      .sort(function(a, b){
        return (a.boundingClientRect.top - b.boundingClientRect.top) || (a.boundingClientRect.left - b.boundingClientRect.left);
      })
      .forEach(function(en, i){
        var el = en.target;
        io.unobserve(el);
        el.style.setProperty('--rise-delay', Math.min(i, 8) * 60 + 'ms');
        el.classList.add('is-in');
      });
    /* you scrolled past it before it could make an entrance. no hard feelings, just show it */
    document.querySelectorAll('.rise:not(.is-in)').forEach(function(el){
      if(el.getBoundingClientRect().bottom >= 0) return;
      io.unobserve(el);
      el.classList.remove('rise', 'rule-in');
    });
  }, { rootMargin: '0px 0px -40px 0px' });
  document.querySelectorAll('.rise').forEach(function(el){ io.observe(el); });

  /* played once, now clean up. Leftover classes are how hover effects break */
  document.addEventListener('animationend', function(e){
    if(e.animationName !== 'rise') return;
    e.target.classList.remove('rise', 'is-in');
    e.target.style.removeProperty('--rise-delay');
  });
  root.classList.remove('motion-wait');
})();

/* still reading? */
if (window.console) {
  console.log('%cReading the source instead of the posts. Respect.', 'font:italic 20px Georgia,serif;color:#b8432f');
  console.log('There is an adminAuth() on this page. There is no admin. Work that one out.');
}
