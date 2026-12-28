"""Checks Blackjack's hands, dealer and money over thousands of hands."""
import ctypes
import random
import unittest

from console import protocol as p
from tests.game_case import GameCase

BET, PLAY, DEALER, RESULT, BROKE = range(5)
LOSE, PUSH, WIN, NATURAL = range(4)
HIT, STAND, DOUBLE = range(3)


def value(cards):
    ranks = [c % 13 + 1 for c in cards]
    totals = {sum(min(r, 10) for r in ranks) + 10 * n for n in range(ranks.count(1) + 1)}
    return max((t for t in totals if t <= 21), default=min(totals))


class BlackjackTest(GameCase):
    NAME = "blackjack"

    def read(self):
        s = self.state()
        return dict(zip(("mode", "chips", "bet", "choice", "result"), s), dealer=s[7:7 + s[5]], player=s[7 + s[5]:])

    def choose(self, what):
        while self.read()["choice"] != what:
            before = self.read()["choice"]
            self.tap(p.KEY_RIGHT if what > before else p.KEY_LEFT)
            if self.read()["choice"] == before:
                return False
        self.tap(p.KEY_ENTER)
        return True

    def test_thousands_of_hands(self):
        chooser, seen, first_cards = random.Random(2), {}, [0] * 52
        self.start(77)
        for _ in range(4000):
            chips = self.read()["chips"]
            for _ in range(chooser.randrange(4)):
                self.tap(chooser.choice([p.KEY_UP, p.KEY_UP, p.KEY_DOWN]))
            s = self.read()
            bet = s["bet"]
            self.assertTrue(s["mode"] == BET and s["chips"] == chips and 10 <= bet <= chips and bet % 10 == 0)
            self.tap(p.KEY_ENTER)
            s = self.read()
            first_cards[s["player"][0]] += 1
            doubled = False
            natural = value(s["player"]) == 21, value(s["dealer"]) == 21
            if any(natural):
                self.assertIn(s["mode"], (RESULT, BROKE))
                self.assertEqual(s["result"], PUSH if all(natural) else NATURAL if natural[0] else LOSE)
            else:
                self.assertEqual((s["mode"], s["chips"]), (PLAY, chips - bet))
                self.assertGreater(self.area(24, 20, 17, 23).count(p.BLUE), 100)
            while s["mode"] == PLAY:
                what, before = chooser.choice([HIT, HIT, STAND, DOUBLE]), s
                allowed = len(s["player"]) == 2 and s["chips"] >= bet
                self.assertEqual(self.choose(what), what != DOUBLE or allowed)
                s = self.read()
                if what == DOUBLE and not allowed:
                    self.choose(STAND)
                    s = self.read()
                elif what == DOUBLE:
                    doubled = True
                self.assertEqual(s["player"][:len(before["player"])], before["player"])
                if what == HIT and value(s["player"]) < 21:
                    self.assertEqual(s["mode"], PLAY)
            stake, frames = 2 * bet if doubled else bet, 0
            while s["mode"] == DEALER:
                self.frame()
                s, frames = self.read(), frames + 1
                self.assertLess(frames, 200)
            you, dealer = value(s["player"]), value(s["dealer"])
            cards = s["player"] + s["dealer"]
            self.assertEqual(len(set(cards)), len(cards))
            if doubled:
                self.assertEqual(len(s["player"]), 3)
            if not any(natural):
                if you > 21:
                    self.assertEqual((s["result"], len(s["dealer"])), (LOSE, 2))
                else:
                    self.assertGreaterEqual(dealer, 17)
                    self.assertLess(value(s["dealer"][:-1]) if len(s["dealer"]) > 2 else 0, 17)
                    self.assertEqual(s["result"], WIN if dealer > 21 or you > dealer else PUSH if you == dealer else LOSE)
            won = {LOSE: -stake, PUSH: 0, WIN: stake, NATURAL: bet * 3 // 2}[s["result"]]
            self.assertEqual(s["chips"], chips + won)
            self.assertEqual(s["mode"], BROKE if s["chips"] < 10 else RESULT)
            key = s["result"], doubled, s["mode"]
            seen[key] = seen.get(key, 0) + 1
            broke = s["mode"] == BROKE
            self.tap(p.KEY_ENTER)
            s = self.read()
            self.assertEqual((s["mode"], s["chips"], s["bet"]),
                             (BET, 100, 10) if broke else (BET, chips + won, min(bet, (chips + won) // 10 * 10)))
        for want in ((LOSE, False, RESULT), (LOSE, True, RESULT), (LOSE, False, BROKE), (WIN, False, RESULT), (WIN, True, RESULT),
                     (PUSH, False, RESULT), (NATURAL, False, RESULT)):
            self.assertGreater(seen.get(want, 0), 5, want)
        self.assertGreater(min(first_cards), 40)
        self.assertLess(max(first_cards), 120)

    def test_limits(self):
        self.start(1)
        self.c.blackjack_chips(ctypes.c_int(99999))
        for _ in range(1100):
            self.tap(p.KEY_UP)
        self.assertEqual(self.read()["bet"], 9990)
        for _ in range(60):
            self.tap(p.KEY_ENTER)
            if self.read()["mode"] == PLAY:
                self.choose(STAND)
            while self.read()["mode"] == DEALER:
                self.frame()
            self.assertLessEqual(self.read()["chips"], 99999)
            self.tap(p.KEY_ENTER)


if __name__ == "__main__":
    unittest.main()
