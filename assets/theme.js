/* frame-ancestors doesn't work from a meta tag and GitHub Pages won't send headers, so this
   breaks out of iframes by hand. Live domain only, or it eats my own previews. So: no
   clickjacking PoC for you today. */
(function () {
  try {
    if (location.hostname === 'blog.anmolbakshi.com' && window.top !== window.self) {
      window.top.location = window.self.location;
    }
  } catch (e) { document.documentElement.style.display = 'none'; }
})();

/* I used to run a small analytics script. It is gone, and this cleans up the id it left behind. */
try { localStorage.removeItem('_rid'); } catch (e) { /* private mode */ }

/* Runs in <head> on purpose. Defer it and dark mode users get a white flash at 2am. */
(function () {
  var stored = null;
  try { stored = localStorage.getItem('dispatch-theme'); } catch (e) { /* private mode */ }
  var theme = stored || (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.documentElement.setAttribute('data-theme', theme);
})();

/* Keep the content hidden until the entrance is ready, otherwise it shows, vanishes and shows
   again. If the main script dies, give up after 2s and show the page like it's 1999. */
(function(){
  if(!document.currentScript.hasAttribute('data-entrance')) return;
  var root = document.documentElement;
  root.classList.add('motion-wait');
  setTimeout(function(){ root.classList.remove('motion-wait'); }, 2000);
})();
