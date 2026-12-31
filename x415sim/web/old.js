/* The version without a server only, and in the old language on purpose: it has to run where the rest of the page can not even be read.
   The words are already in the page, in both languages; here one of them is chosen. */
(function () {
  var why = null;
  if (location.protocol === 'file:') why = 'file';
  else if (typeof WebAssembly !== 'object' || typeof Worker !== 'function' || !window.indexedDB || !window.structuredClone || ![].findLast || !('noModule' in document.createElement('script'))) why = 'old';
  function tell(what) { window.CANNOT = true; document.getElementById('cannot_' + what).hidden = false; document.getElementById('begins').hidden = true; }
  if (why) tell(why);
  else window.addEventListener('error', function () { if (!document.querySelector('header')) tell('old'); });
})();
