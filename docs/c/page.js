/* 白紙系列節日主題：聖誕 12/1–12/26、農曆新年從除夕前一週到元宵，期間自動換成節日風格。期間內自己選了別的風格就照他的，過了期間回到原本的風格 */
window.BZ_HOLI = window.BZ_HOLI || (function () {
  var CNY = { 2025: 129, 2026: 217, 2027: 206, 2028: 126, 2029: 213, 2030: 203, 2031: 123, 2032: 211, 2033: 131, 2034: 219, 2035: 208, 2036: 128, 2037: 215, 2038: 204, 2039: 124, 2040: 212, 2041: 201, 2042: 122, 2043: 210, 2044: 130, 2045: 217, 2046: 206, 2047: 126, 2048: 214, 2049: 202, 2050: 123 };   // 農曆正月初一（香港天文台、中央氣象署曆表）
  var SK = 'skin-holiday-skip', memo = {};
  function cny(y) {   // 這一年的正月初一；表外的年份用瀏覽器內建農曆推算
    if (y in memo) return memo[y];
    var v = CNY[y], r = null;
    if (v) r = new Date(y, Math.floor(v / 100) - 1, v % 100);
    else try {
      var f = new Intl.DateTimeFormat('en-u-ca-chinese', { timeZone: 'Asia/Taipei', month: 'numeric', day: 'numeric' });
      for (var i = 0; i < 35 && !r; i++) {
        var d = new Date(y, 0, 19 + i, 12), p = f.formatToParts(d), m = '', dd = '';
        for (var j = 0; j < p.length; j++) { if (p[j].type === 'month') m = p[j].value; if (p[j].type === 'day') dd = p[j].value; }
        if (m === '1' && dd === '1') r = new Date(y, 0, 19 + i);
      }
    } catch (e) {}
    return (memo[y] = r);
  }
  var md = function (d) { return (d.getMonth() + 1) + '/' + d.getDate(); };
  function info(now) {   // 現在是不是節日期間
    var d = now || new Date(), y = d.getFullYear(), t = new Date(y, d.getMonth(), d.getDate()).getTime();
    if (d.getMonth() === 11 && d.getDate() <= 26) return { id: 'xmas-' + y, skin: 'xmas', name: '聖誕', theme: '聖誕小屋', icon: '🎄', from: '12/1', to: '12/26' };
    var c = cny(y);
    if (c) {
      var s = new Date(y, c.getMonth(), c.getDate() - 8), e = new Date(y, c.getMonth(), c.getDate() + 14);
      if (t >= s.getTime() && t <= e.getTime()) return { id: 'cny-' + y, skin: 'cny', name: '新年', theme: '新春書齋', icon: '🧧', from: md(s), to: md(e) };
    }
    return null;
  }
  function active(now) { var h = info(now); try { if (h && localStorage.getItem(SK) === h.id) return null; } catch (e) {} return h; }
  function picked(k) {   // 他自己點了一個風格：節日期間選節日風格只是「照節日走」，不存成他的風格；選別的就這次節日先不換
    var h = info(); if (!h) return true;
    try { if (k === h.skin) { localStorage.removeItem(SK); return false; } localStorage.setItem(SK, h.id); } catch (e) {}
    return true;
  }
  function note() { var h = info(); return h ? h.icon + ' ' + h.name + '期間（' + h.from + '–' + h.to + '）會自動換成「' + h.theme + '」；想用別的直接選，過了期間就回到你原本的風格。' : ''; }
  return { info: info, active: active, picked: picked, note: note, cny: cny, key: SK };
})();
try{var hh=window.BZ_HOLI&&BZ_HOLI.active(),k=hh?hh.skin:localStorage.getItem("skin")||({light:"morning",dark:"night"})[localStorage.getItem("theme")]||"auto",h=new Date().getHours();if(["auto","morning","night","kraft","ink","matcha","xmas","cny"].indexOf(k)<0)k="auto";if(k==="auto")k=h>=6&&h<18?"morning":"night";if(k!=="morning")document.documentElement.dataset.skin=k}catch(e){}
try{var bg=localStorage.getItem("bz-big");if(bg==="dark"||bg==="light")document.documentElement.setAttribute("data-big",bg)}catch(e){}
