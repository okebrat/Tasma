"""Temporary p2p.db only. Timestamps are virtual seconds."""
import unittest
from contextlib import closing
import meet252
from meet252 import p2p

A, B, C = [f"{n:016x}" for n in range(3)]
OFFER = '{"o":"local"}'


def post(who, at, *, level="v720", **fields):
    data = dict(id=who, secret=who * 2, at=10, level=level, want=0)
    return p2p.meet("local", dict(data, **fields), at)


def rows(sql):
    with closing(p2p.book()) as con:
        return [tuple(r) for r in con.execute(sql)]


class Calls(unittest.TestCase):
    setUp = meet252.Meet.setUp

    def reserve(self):
        post(A, 1000, last=30, free=1)
        self.assertEqual(post(B, 1001, want=1)["peers"], [A])
        self.assertEqual(rows("select target,source from calls"), [(A, B)])

    def test_target_bye(self):
        self.reserve()
        post(B, 1002, send=[[A, OFFER]])
        post(A, 1003, bye=1)
        self.assertEqual(rows("select * from calls"), [])
        self.assertEqual(rows("select * from mail"), [])
        self.assertFalse(post(C, 1004, want=1)["peers"])

    def test_unread_offer_expires_and_next_offer_arrives_once(self):
        self.reserve()
        post(B, 1002, send=[[A, OFFER]])
        self.assertEqual(rows("select count(*) from mail"), [(1,)])
        p2p.tidy(1032)
        self.assertEqual(rows("select count(*) from mail"), [(1,)])
        p2p.tidy(1063)
        self.assertEqual(rows("select count(*) from mail"), [(0,)])
        self.assertEqual(post(A, 1064, last=30, free=1)["mail"], [])
        self.assertEqual(post(C, 1065, want=1)["peers"], [A])
        post(C, 1066, send=[[A, OFFER]])
        self.assertEqual(post(A, 1067)["mail"], [[C, OFFER]])
        self.assertEqual(post(A, 1068)["mail"], [])

    def test_source_bye_before_offer(self):
        self.reserve()
        post(B, 1002, bye=1)
        self.assertEqual(rows("select * from calls"), [])
        post(A, 1003, last=30, free=1)
        self.assertEqual(post(C, 1004, want=1)["peers"], [A])

    def test_source_bye_after_offer(self):
        self.reserve()
        post(B, 1002, send=[[A, OFFER]])
        post(B, 1003, bye=1)
        self.assertEqual(rows("select * from calls"), [])
        result = post(A, 1010, last=30, free=1)
        self.assertEqual((result["mail"], post(C, 1011, want=1)["peers"]), ([], [A]))

    def test_source_bye_with_queued_offer(self):
        self.reserve()
        post(B, 1002, bye=1, send=[[A, OFFER]])
        self.assertEqual(post(A, 1010, last=30, free=1)["mail"], [])

    def test_level_switch(self):
        self.reserve()
        post(A, 1002, level="v360", last=30, free=1)
        self.assertFalse(post(C, 1003, want=1)["peers"])
        post(A, 1007, level="v360", last=30, free=1)
        self.assertEqual(post(C, 1008, level="v360", want=1)["peers"], [A])
        self.assertEqual(rows("select source from calls"), [(C,)])

    def test_crossed_calls(self):
        post(A, 1000, last=30, free=8)
        self.assertEqual(post(B, 1001, last=30, free=8, want=1)["peers"], [A])
        self.assertEqual(post(A, 1001, last=30, free=8, want=1)["peers"], [B])
        self.assertEqual(rows("select count(*) from calls"), [(2,)])
        post(B, 1002, last=30, known=[A], free=7, send=[[A, OFFER]])
        post(A, 1002, last=30, known=[B], free=7, send=[[B, OFFER]])
        post(B, 1003, last=30, known=[A], free=7)
        self.assertEqual(rows("select * from calls"), [])
        self.assertEqual(rows("select free from peers"), [(7,), (7,)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
