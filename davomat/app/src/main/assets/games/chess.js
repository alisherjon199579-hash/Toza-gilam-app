/* Shaxmat mantig'i va kompyuter raqib. Kvadrat: sq = qator*8 + ustun, 0-qator = 8-gorizontal (yuqori). */
(function (root) {
  'use strict';
  var KN = [[-2,-1],[-2,1],[-1,-2],[-1,2],[1,-2],[1,2],[2,-1],[2,1]];
  var DIAG = [[-1,-1],[-1,1],[1,-1],[1,1]];
  var ORTH = [[-1,0],[1,0],[0,-1],[0,1]];
  var ALL = DIAG.concat(ORTH);
  var START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';

  function isWhite(p) { return p && p === p.toUpperCase(); }
  function colorOf(p) { return p ? (isWhite(p) ? 'w' : 'b') : null; }
  function inB(r, f) { return r >= 0 && r < 8 && f >= 0 && f < 8; }
  function sqName(sq) { return 'abcdefgh'[sq % 8] + (8 - Math.floor(sq / 8)); }
  function nameSq(n) { return (8 - parseInt(n[1], 10)) * 8 + 'abcdefgh'.indexOf(n[0]); }

  function fromFEN(fen) {
    var parts = fen.trim().split(/\s+/);
    var b = new Array(64).fill(null), r = 0, f = 0;
    for (var i = 0; i < parts[0].length; i++) {
      var ch = parts[0][i];
      if (ch === '/') { r++; f = 0; }
      else if (/\d/.test(ch)) f += parseInt(ch, 10);
      else { b[r * 8 + f] = ch; f++; }
    }
    var cs = parts[2] || '-';
    return {
      b: b, turn: parts[1] || 'w',
      castle: { K: cs.indexOf('K') >= 0, Q: cs.indexOf('Q') >= 0, k: cs.indexOf('k') >= 0, q: cs.indexOf('q') >= 0 },
      ep: parts[3] && parts[3] !== '-' ? nameSq(parts[3]) : -1,
      half: parseInt(parts[4] || '0', 10), full: parseInt(parts[5] || '1', 10),
      hist: [], keys: []
    };
  }

  function key(s) {
    var k = s.b.map(function (p) { return p || '.'; }).join('') + s.turn +
      (s.castle.K ? 'K' : '') + (s.castle.Q ? 'Q' : '') + (s.castle.k ? 'k' : '') + (s.castle.q ? 'q' : '');
    // en passant faqat haqiqatan olish mumkin bo'lsa pozitsiyaga ta'sir qiladi
    if (s.ep >= 0) {
      var pawn = s.turn === 'w' ? 'P' : 'p', er = Math.floor(s.ep / 8) + (s.turn === 'w' ? 1 : -1), ef = s.ep % 8;
      if ((inB(er, ef - 1) && s.b[er * 8 + ef - 1] === pawn) || (inB(er, ef + 1) && s.b[er * 8 + ef + 1] === pawn)) k += s.ep;
    }
    return k;
  }

  function attacked(s, sq, by) {
    var b = s.b, r = Math.floor(sq / 8), f = sq % 8, i, rr, ff, p;
    var pr = by === 'w' ? r + 1 : r - 1, pawn = by === 'w' ? 'P' : 'p';
    if (inB(pr, f - 1) && b[pr * 8 + f - 1] === pawn) return true;
    if (inB(pr, f + 1) && b[pr * 8 + f + 1] === pawn) return true;
    var kn = by === 'w' ? 'N' : 'n', kg = by === 'w' ? 'K' : 'k';
    for (i = 0; i < 8; i++) {
      rr = r + KN[i][0]; ff = f + KN[i][1];
      if (inB(rr, ff) && b[rr * 8 + ff] === kn) return true;
      rr = r + ALL[i][0]; ff = f + ALL[i][1];
      if (inB(rr, ff) && b[rr * 8 + ff] === kg) return true;
    }
    var bq = by === 'w' ? 'BQ' : 'bq', rq = by === 'w' ? 'RQ' : 'rq';
    for (i = 0; i < 4; i++) {
      rr = r + DIAG[i][0]; ff = f + DIAG[i][1];
      while (inB(rr, ff)) {
        p = b[rr * 8 + ff];
        if (p) { if (bq.indexOf(p) >= 0) return true; break; }
        rr += DIAG[i][0]; ff += DIAG[i][1];
      }
      rr = r + ORTH[i][0]; ff = f + ORTH[i][1];
      while (inB(rr, ff)) {
        p = b[rr * 8 + ff];
        if (p) { if (rq.indexOf(p) >= 0) return true; break; }
        rr += ORTH[i][0]; ff += ORTH[i][1];
      }
    }
    return false;
  }

  function kingSq(s, color) {
    var k = color === 'w' ? 'K' : 'k';
    for (var i = 0; i < 64; i++) if (s.b[i] === k) return i;
    return -1;
  }

  function inCheck(s, color) {
    color = color || s.turn;
    var k = kingSq(s, color);
    return k >= 0 && attacked(s, k, color === 'w' ? 'b' : 'w');
  }

  function pseudo(s, capturesOnly) {
    var b = s.b, me = s.turn, out = [], sq, p, r, f, i, rr, ff, t;
    function add(from, to, flag, promo) {
      out.push({ from: from, to: to, piece: b[from], captured: flag === 'e' ? b[to + (me === 'w' ? 8 : -8)] : b[to], flag: flag || 'n', promo: promo || null });
    }
    for (sq = 0; sq < 64; sq++) {
      p = b[sq];
      if (!p || colorOf(p) !== me) continue;
      r = Math.floor(sq / 8); f = sq % 8;
      var up = p.toUpperCase();
      if (up === 'P') {
        var dir = me === 'w' ? -1 : 1, startR = me === 'w' ? 6 : 1, promoR = me === 'w' ? 0 : 7;
        rr = r + dir;
        if (!capturesOnly && inB(rr, f) && !b[rr * 8 + f]) {
          if (rr === promoR) ['q', 'r', 'b', 'n'].forEach(function (pp) { add(sq, rr * 8 + f, 'n', pp); });
          else {
            add(sq, rr * 8 + f);
            if (r === startR && !b[(r + 2 * dir) * 8 + f]) add(sq, (r + 2 * dir) * 8 + f, 'b');
          }
        }
        if (capturesOnly && inB(rr, f) && rr === promoR && !b[rr * 8 + f]) add(sq, rr * 8 + f, 'n', 'q');
        for (i = -1; i <= 1; i += 2) {
          ff = f + i;
          if (!inB(rr, ff)) continue;
          t = rr * 8 + ff;
          if (b[t] && colorOf(b[t]) !== me) {
            if (rr === promoR) ['q', 'r', 'b', 'n'].forEach(function (pp) { add(sq, t, 'c', pp); });
            else add(sq, t, 'c');
          } else if (t === s.ep) add(sq, t, 'e');
        }
      } else if (up === 'N' || up === 'K') {
        var steps = up === 'N' ? KN : ALL;
        for (i = 0; i < 8; i++) {
          rr = r + steps[i][0]; ff = f + steps[i][1];
          if (!inB(rr, ff)) continue;
          t = rr * 8 + ff;
          if (!b[t]) { if (!capturesOnly) add(sq, t); }
          else if (colorOf(b[t]) !== me) add(sq, t, 'c');
        }
        if (up === 'K' && !capturesOnly) {
          var opp = me === 'w' ? 'b' : 'w', home = me === 'w' ? 60 : 4;
          var cK = me === 'w' ? s.castle.K : s.castle.k, cQ = me === 'w' ? s.castle.Q : s.castle.q;
          var rook = me === 'w' ? 'R' : 'r';
          if (sq === home && (cK || cQ) && !attacked(s, home, opp)) {
            if (cK && b[home + 3] === rook && !b[home + 1] && !b[home + 2] && !attacked(s, home + 1, opp) && !attacked(s, home + 2, opp))
              add(home, home + 2, 'k');
            if (cQ && b[home - 4] === rook && !b[home - 1] && !b[home - 2] && !b[home - 3] && !attacked(s, home - 1, opp) && !attacked(s, home - 2, opp))
              add(home, home - 2, 'q');
          }
        }
      } else {
        var dirs = up === 'B' ? DIAG : (up === 'R' ? ORTH : ALL);
        for (i = 0; i < dirs.length; i++) {
          rr = r + dirs[i][0]; ff = f + dirs[i][1];
          while (inB(rr, ff)) {
            t = rr * 8 + ff;
            if (!b[t]) { if (!capturesOnly) add(sq, t); }
            else { if (colorOf(b[t]) !== me) add(sq, t, 'c'); break; }
            rr += dirs[i][0]; ff += dirs[i][1];
          }
        }
      }
    }
    return out;
  }

  var CORNER = { 63: 'K', 56: 'Q', 7: 'k', 0: 'q' };

  function make(s, m) {
    var b = s.b, me = s.turn;
    s.hist.push({ m: m, castle: { K: s.castle.K, Q: s.castle.Q, k: s.castle.k, q: s.castle.q }, ep: s.ep, half: s.half });
    b[m.to] = m.promo ? (me === 'w' ? m.promo.toUpperCase() : m.promo) : m.piece;
    b[m.from] = null;
    if (m.flag === 'e') b[m.to + (me === 'w' ? 8 : -8)] = null;
    if (m.flag === 'k') { b[m.to - 1] = b[m.to + 1]; b[m.to + 1] = null; }
    if (m.flag === 'q') { b[m.to + 1] = b[m.to - 2]; b[m.to - 2] = null; }
    if (m.piece === 'K') { s.castle.K = s.castle.Q = false; }
    if (m.piece === 'k') { s.castle.k = s.castle.q = false; }
    if (CORNER[m.from]) s.castle[CORNER[m.from]] = false;
    if (CORNER[m.to]) s.castle[CORNER[m.to]] = false;
    s.ep = m.flag === 'b' ? (m.from + m.to) / 2 : -1;
    s.half = (m.piece === 'P' || m.piece === 'p' || m.captured) ? 0 : s.half + 1;
    if (me === 'b') s.full++;
    s.turn = me === 'w' ? 'b' : 'w';
  }

  function undo(s) {
    var h = s.hist.pop();
    if (!h) return null;
    var m = h.m, b = s.b;
    s.turn = s.turn === 'w' ? 'b' : 'w';
    var me = s.turn;
    if (me === 'b') s.full--;
    b[m.from] = m.piece;
    if (m.flag === 'e') { b[m.to] = null; b[m.to + (me === 'w' ? 8 : -8)] = m.captured; }
    else b[m.to] = m.captured || null;
    if (m.flag === 'k') { b[m.to + 1] = b[m.to - 1]; b[m.to - 1] = null; }
    if (m.flag === 'q') { b[m.to - 2] = b[m.to + 1]; b[m.to + 1] = null; }
    s.castle = h.castle; s.ep = h.ep; s.half = h.half;
    return m;
  }

  function legal(s, capturesOnly) {
    var me = s.turn, out = [];
    var ms = pseudo(s, capturesOnly);
    for (var i = 0; i < ms.length; i++) {
      make(s, ms[i]);
      if (!inCheck(s, me)) out.push(ms[i]);
      undo(s);
    }
    return out;
  }

  function perft(s, depth) {
    if (depth === 0) return 1;
    var ms = legal(s), n = 0;
    if (depth === 1) return ms.length;
    for (var i = 0; i < ms.length; i++) { make(s, ms[i]); n += perft(s, depth - 1); undo(s); }
    return n;
  }

  function insufficient(s) {
    var minors = [], others = 0;
    for (var i = 0; i < 64; i++) {
      var p = s.b[i];
      if (!p || p === 'K' || p === 'k') continue;
      var u = p.toUpperCase();
      if (u === 'B' || u === 'N') minors.push({ p: u, c: colorOf(p), sqc: (Math.floor(i / 8) + i % 8) % 2 });
      else others++;
    }
    if (others) return false;
    if (minors.length <= 1) return true;
    // faqat bir xil rangdagi kataklarda turgan fillar
    return minors.every(function (m) { return m.p === 'B' && m.sqc === minors[0].sqc; });
  }

  function status(s) {
    var ms = legal(s);
    if (!ms.length) return inCheck(s) ? { over: true, result: s.turn === 'w' ? 'b' : 'w', reason: 'mat' } : { over: true, result: 'draw', reason: 'pat' };
    if (s.half >= 100) return { over: true, result: 'draw', reason: '50 yurish' };
    if (insufficient(s)) return { over: true, result: 'draw', reason: 'kuch yetarli emas' };
    var k = key(s), cnt = 0;
    for (var i = 0; i < s.keys.length; i++) if (s.keys[i] === k) cnt++;
    if (cnt >= 2) return { over: true, result: 'draw', reason: 'uch marta takror' };
    return { over: false, moves: ms };
  }

  var LET = { N: 'N', B: 'B', R: 'R', Q: 'Q', K: 'K' };
  function san(s, m) {
    var up = m.piece.toUpperCase(), out;
    if (m.flag === 'k') out = 'O-O';
    else if (m.flag === 'q') out = 'O-O-O';
    else {
      out = '';
      if (up !== 'P') {
        out = LET[up];
        var amb = legal(s).filter(function (o) { return o.piece === m.piece && o.to === m.to && o.from !== m.from; });
        if (amb.length) {
          var sameF = amb.some(function (o) { return o.from % 8 === m.from % 8; });
          var sameR = amb.some(function (o) { return Math.floor(o.from / 8) === Math.floor(m.from / 8); });
          if (!sameF) out += sqName(m.from)[0];
          else if (!sameR) out += sqName(m.from)[1];
          else out += sqName(m.from);
        }
      } else if (m.captured) out = sqName(m.from)[0];
      if (m.captured) out += 'x';
      out += sqName(m.to);
      if (m.promo) out += '=' + m.promo.toUpperCase();
    }
    make(s, m);
    if (inCheck(s)) out += legal(s).length ? '+' : '#';
    undo(s);
    return out;
  }

  // ---------------- Kompyuter raqib
  var VAL = { P: 100, N: 320, B: 330, R: 500, Q: 900, K: 0 };
  var PST = {
    P: [0,0,0,0,0,0,0,0, 50,50,50,50,50,50,50,50, 10,10,20,30,30,20,10,10, 5,5,10,25,25,10,5,5, 0,0,0,20,20,0,0,0, 5,-5,-10,0,0,-10,-5,5, 5,10,10,-20,-20,10,10,5, 0,0,0,0,0,0,0,0],
    N: [-50,-40,-30,-30,-30,-30,-40,-50, -40,-20,0,0,0,0,-20,-40, -30,0,10,15,15,10,0,-30, -30,5,15,20,20,15,5,-30, -30,0,15,20,20,15,0,-30, -30,5,10,15,15,10,5,-30, -40,-20,0,5,5,0,-20,-40, -50,-40,-30,-30,-30,-30,-40,-50],
    B: [-20,-10,-10,-10,-10,-10,-10,-20, -10,0,0,0,0,0,0,-10, -10,0,5,10,10,5,0,-10, -10,5,5,10,10,5,5,-10, -10,0,10,10,10,10,0,-10, -10,10,10,10,10,10,10,-10, -10,5,0,0,0,0,5,-10, -20,-10,-10,-10,-10,-10,-10,-20],
    R: [0,0,0,0,0,0,0,0, 5,10,10,10,10,10,10,5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, 0,0,0,5,5,0,0,0],
    Q: [-20,-10,-10,-5,-5,-10,-10,-20, -10,0,0,0,0,0,0,-10, -10,0,5,5,5,5,0,-10, -5,0,5,5,5,5,0,-5, 0,0,5,5,5,5,0,-5, -10,5,5,5,5,5,0,-10, -10,0,5,0,0,0,0,-10, -20,-10,-10,-5,-5,-10,-10,-20],
    K: [-30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30, -20,-30,-30,-40,-40,-30,-30,-20, -10,-20,-20,-20,-20,-20,-20,-10, 20,20,0,0,0,0,20,20, 20,30,10,0,0,10,30,20],
    KE: [-50,-40,-30,-20,-20,-30,-40,-50, -30,-20,-10,0,0,-10,-20,-30, -30,-10,20,30,30,20,-10,-30, -30,-10,30,40,40,30,-10,-30, -30,-10,30,40,40,30,-10,-30, -30,-10,20,30,30,20,-10,-30, -30,-30,0,0,0,0,-30,-30, -50,-30,-30,-30,-30,-30,-30,-50]
  };

  function evaluate(s) {
    var score = 0, mat = 0, i, p;
    for (i = 0; i < 64; i++) { p = s.b[i]; if (p && p.toUpperCase() !== 'P' && p.toUpperCase() !== 'K') mat += VAL[p.toUpperCase()]; }
    var endgame = mat <= 1300;
    for (i = 0; i < 64; i++) {
      p = s.b[i];
      if (!p) continue;
      var u = p.toUpperCase(), w = isWhite(p);
      var idx = w ? i : (7 - Math.floor(i / 8)) * 8 + i % 8;
      var t = (u === 'K' && endgame) ? PST.KE : PST[u];
      var v = VAL[u] + t[idx];
      score += w ? v : -v;
    }
    return s.turn === 'w' ? score : -score;
  }

  var MATE = 100000;
  function order(ms) {
    return ms.sort(function (a, b) {
      var va = (a.captured ? 10 * VAL[a.captured.toUpperCase()] - VAL[a.piece.toUpperCase()] / 10 : 0) + (a.promo ? 800 : 0);
      var vb = (b.captured ? 10 * VAL[b.captured.toUpperCase()] - VAL[b.piece.toUpperCase()] / 10 : 0) + (b.promo ? 800 : 0);
      return vb - va;
    });
  }

  function quiesce(s, alpha, beta, depth, ctx) {
    ctx.nodes++;
    var stand = evaluate(s);
    if (stand >= beta) return beta;
    if (stand > alpha) alpha = stand;
    if (depth <= 0) return alpha;
    var ms = order(legal(s, true));
    for (var i = 0; i < ms.length; i++) {
      make(s, ms[i]);
      var sc = -quiesce(s, -beta, -alpha, depth - 1, ctx);
      undo(s);
      if (sc >= beta) return beta;
      if (sc > alpha) alpha = sc;
    }
    return alpha;
  }

  function negamax(s, depth, alpha, beta, ply, ctx) {
    ctx.nodes++;
    if (ctx.nodes > ctx.limit) ctx.stop = true;
    if (ply > 0 && (s.half >= 100 || insufficient(s))) return 0;
    var ms = legal(s);
    if (!ms.length) return inCheck(s) ? -MATE + ply : 0;
    if (depth <= 0) return quiesce(s, alpha, beta, 4, ctx);
    order(ms);
    var best = -Infinity;
    for (var i = 0; i < ms.length; i++) {
      make(s, ms[i]);
      var sc = -negamax(s, depth - 1, -beta, -alpha, ply + 1, ctx);
      undo(s);
      if (sc > best) best = sc;
      if (sc > alpha) alpha = sc;
      if (alpha >= beta || ctx.stop) break;
    }
    return best;
  }

  /* level: 1 (oson), 2 (o'rta), 3 (qiyin) */
  function bestMove(s, level, rnd) {
    rnd = rnd || Math.random;
    var ms = legal(s);
    if (!ms.length) return null;
    var depth = level >= 3 ? 3 : (level === 2 ? 2 : 1);
    var ctx = { nodes: 0, limit: level >= 3 ? 400000 : 150000, stop: false };
    order(ms);
    var scored = [];
    for (var i = 0; i < ms.length; i++) {
      make(s, ms[i]);
      var sc = -negamax(s, depth - 1, -Infinity, Infinity, 1, ctx);
      undo(s);
      scored.push({ m: ms[i], sc: sc });
    }
    scored.sort(function (a, b) { return b.sc - a.sc; });
    // oson darajada ba'zan xato qiladi
    var spread = level <= 1 ? 120 : (level === 2 ? 25 : 0);
    var top = scored.filter(function (x) { return x.sc >= scored[0].sc - spread; });
    if (level <= 1 && rnd() < 0.25) top = scored.slice(0, Math.min(5, scored.length));
    return top[Math.floor(rnd() * top.length)].m;
  }

  /* O'yin obyekti - interfeys uchun qulay qobiq */
  function Game(fen) {
    this.s = fromFEN(fen || START);
    this.sanList = [];
  }
  Game.prototype.moves = function (from) {
    var ms = legal(this.s);
    return from === undefined ? ms : ms.filter(function (m) { return m.from === from; });
  };
  Game.prototype.play = function (m) {
    var sn = san(this.s, m);
    this.s.keys.push(key(this.s));
    make(this.s, m);
    this.sanList.push(sn);
    return sn;
  };
  Game.prototype.takeBack = function () {
    if (!this.s.hist.length) return false;
    undo(this.s); this.s.keys.pop(); this.sanList.pop();
    return true;
  };
  Game.prototype.status = function () { return status(this.s); };
  Game.prototype.inCheck = function () { return inCheck(this.s); };
  Game.prototype.kingSq = function (c) { return kingSq(this.s, c || this.s.turn); };
  Game.prototype.ai = function (level, rnd) { return bestMove(this.s, level, rnd); };
  Game.prototype.lastMove = function () { var h = this.s.hist[this.s.hist.length - 1]; return h ? h.m : null; };

  var api = { START: START, fromFEN: fromFEN, legal: legal, make: make, undo: undo, perft: perft, inCheck: inCheck,
    status: status, san: san, bestMove: bestMove, sqName: sqName, nameSq: nameSq, evaluate: evaluate, Game: Game };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Chess = api;
})(this);
