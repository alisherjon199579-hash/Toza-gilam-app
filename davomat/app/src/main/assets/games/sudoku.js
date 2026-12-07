/* Sudoku: yagona yechimli jumboq yaratish va yechish. Katak qiymati 0 = bo'sh. */
(function (root) {
  'use strict';
  function rowOf(i) { return Math.floor(i / 9); }
  function colOf(i) { return i % 9; }
  function boxOf(i) { return Math.floor(rowOf(i) / 3) * 3 + Math.floor(colOf(i) / 3); }

  function candidates(g, i) {
    var used = 0, r = rowOf(i), c = colOf(i), b = boxOf(i);
    for (var k = 0; k < 9; k++) {
      used |= 1 << g[r * 9 + k];
      used |= 1 << g[k * 9 + c];
      var br = Math.floor(b / 3) * 3 + Math.floor(k / 3), bc = (b % 3) * 3 + k % 3;
      used |= 1 << g[br * 9 + bc];
    }
    var out = [];
    for (var v = 1; v <= 9; v++) if (!(used & (1 << v))) out.push(v);
    return out;
  }

  /* Yechimlar sonini sanaydi (limitgacha). Eng kam variantli katakdan boshlaydi. */
  function countSolutions(g, limit, rnd, collect) {
    var best = -1, bestC = null;
    for (var i = 0; i < 81; i++) {
      if (g[i]) continue;
      var c = candidates(g, i);
      if (!c.length) return 0;
      if (!bestC || c.length < bestC.length) { best = i; bestC = c; if (c.length === 1) break; }
    }
    if (best < 0) { if (collect) collect.push(g.slice()); return 1; }
    if (rnd) shuffle(bestC, rnd);
    var n = 0;
    for (var j = 0; j < bestC.length; j++) {
      g[best] = bestC[j];
      n += countSolutions(g, limit - n, rnd, collect);
      g[best] = 0;
      if (n >= limit) break;
    }
    return n;
  }

  function shuffle(a, rnd) {
    for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(rnd() * (i + 1)); var t = a[i]; a[i] = a[j]; a[j] = t; }
    return a;
  }

  function solve(puzzle) {
    var g = puzzle.slice(), out = [];
    countSolutions(g, 1, null, out);
    return out[0] || null;
  }

  var CLUES = { 1: 40, 2: 32, 3: 27 };

  /* level: 1 oson, 2 o'rta, 3 qiyin */
  function generate(level, rnd) {
    rnd = rnd || Math.random;
    var full = new Array(81).fill(0), sol = [];
    countSolutions(full, 1, rnd, sol);
    var solution = sol[0];
    var puzzle = solution.slice();
    var target = CLUES[level] || 32;
    var order = shuffle(Array.from({ length: 81 }, function (_, i) { return i; }), rnd);
    var clues = 81;
    for (var k = 0; k < order.length && clues > target; k++) {
      var i = order[k], keep = puzzle[i];
      puzzle[i] = 0;
      if (countSolutions(puzzle.slice(), 2) !== 1) puzzle[i] = keep;
      else clues--;
    }
    return { puzzle: puzzle, solution: solution, clues: clues };
  }

  function conflicts(g) {
    var bad = {};
    for (var i = 0; i < 81; i++) {
      if (!g[i]) continue;
      for (var j = i + 1; j < 81; j++) {
        if (g[j] !== g[i]) continue;
        if (rowOf(i) === rowOf(j) || colOf(i) === colOf(j) || boxOf(i) === boxOf(j)) { bad[i] = bad[j] = true; }
      }
    }
    return bad;
  }

  function isSolved(g, solution) {
    for (var i = 0; i < 81; i++) if (g[i] !== solution[i]) return false;
    return true;
  }

  var api = { generate: generate, solve: solve, countSolutions: countSolutions, conflicts: conflicts, isSolved: isSolved,
    rowOf: rowOf, colOf: colOf, boxOf: boxOf };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Sudoku = api;
})(this);
