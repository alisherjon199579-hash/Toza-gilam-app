/* Krestik-nolik (kompyuterga qarshi) va xotira o'yini mantig'i. */
(function (root) {
  'use strict';
  var LINES = [[0,1,2],[3,4,5],[6,7,8],[0,3,6],[1,4,7],[2,5,8],[0,4,8],[2,4,6]];

  function winner(b) {
    for (var i = 0; i < LINES.length; i++) {
      var l = LINES[i];
      if (b[l[0]] && b[l[0]] === b[l[1]] && b[l[1]] === b[l[2]]) return { who: b[l[0]], line: l };
    }
    if (b.every(function (x) { return x; })) return { who: 'draw', line: null };
    return null;
  }

  function minimax(b, me, turn, depth) {
    var w = winner(b);
    if (w) return w.who === 'draw' ? 0 : (w.who === me ? 10 - depth : depth - 10);
    var best = turn === me ? -Infinity : Infinity;
    for (var i = 0; i < 9; i++) {
      if (b[i]) continue;
      b[i] = turn;
      var sc = minimax(b, me, turn === 'X' ? 'O' : 'X', depth + 1);
      b[i] = null;
      best = turn === me ? Math.max(best, sc) : Math.min(best, sc);
    }
    return best;
  }

  /* level 1: tasodifiy, 2: ba'zan xato qiladi, 3: yengilmas */
  function tttMove(b, me, level, rnd) {
    rnd = rnd || Math.random;
    var free = [];
    for (var i = 0; i < 9; i++) if (!b[i]) free.push(i);
    if (!free.length) return -1;
    if (level === 1 || (level === 2 && rnd() < 0.35)) return free[Math.floor(rnd() * free.length)];
    var opp = me === 'X' ? 'O' : 'X', bestSc = -Infinity, bests = [];
    free.forEach(function (i) {
      b[i] = me;
      var sc = minimax(b, me, opp, 1);
      b[i] = null;
      if (sc > bestSc) { bestSc = sc; bests = [i]; } else if (sc === bestSc) bests.push(i);
    });
    return bests[Math.floor(rnd() * bests.length)];
  }

  var SYMBOLS = ['🍎','🍋','🍇','🍒','🥝','🍑','🍉','🍍','🥥','🍓','🥕','🌽'];
  function memoryDeck(pairs, rnd) {
    rnd = rnd || Math.random;
    var s = SYMBOLS.slice(0, pairs), deck = s.concat(s);
    for (var i = deck.length - 1; i > 0; i--) { var j = Math.floor(rnd() * (i + 1)); var t = deck[i]; deck[i] = deck[j]; deck[j] = t; }
    return deck;
  }

  var api = { winner: winner, tttMove: tttMove, memoryDeck: memoryDeck };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.MiniGames = api;
})(this);
