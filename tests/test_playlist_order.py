"""Playlist order rules: the same cases as OrderLogicTest.kt and OrderLogicTests.swift."""
from core import playlist_order as O

KEYS = ["k0", "k1", "k2", "k3"]
TITLES = ["banana", "Apple", "cherry", "apple"]
ARTISTS = ["Zed", "amy", "Amy", "Bob"]
ALBUMS = ["B side", "a side", "C side", ""]


def order(by, added=None):
    return O.order(by, KEYS, TITLES, ARTISTS, ALBUMS, added or {})


def test_songs_get_the_time_they_were_added_and_old_ones_count_in_their_order():
    assert O.stamp(["a", "b"], {}, 500, tracked=False) == {"a": 0, "b": 0}
    assert O.stamp(["a", "b", "c"], {"a": 0, "b": 0}, 900, tracked=True) == {"a": 0, "b": 0, "c": 900}
    assert O.stamp(["c", "c"], {"a": 5, "c": 900}, 1000, tracked=True) == {"c": 900}
    assert O.stamp(["a"], {"a": -7}, 1000, tracked=True) == {"a": 0}
    assert O.stamp([], {"a": 5}, 1, tracked=True) == {}
    assert O.stamp(["a", "b"], {"a": "soon", "b": True}, 7, tracked=True) == {"a": 7, "b": 7}    # a damaged time is no time


def test_sort_by_orders():
    assert order("custom") == [0, 1, 2, 3]
    assert order("something else") == [0, 1, 2, 3]
    assert order("title") == [1, 3, 0, 2]
    assert order("artist") == [1, 2, 3, 0]
    assert order("album") == [3, 1, 0, 2]
    assert order("added") == [3, 2, 1, 0]
    assert order("added", {"k1": 900, "k3": 500}) == [1, 3, 2, 0]
    assert order("added", {"k1": 900, "k2": 900}) == [2, 1, 3, 0]
    assert O.order("title", [], [], [], [], {}) == []
    assert O.sort_or_custom("drop table") == "custom"
    assert set(O.SORTS) == set(O.SORT_NAMES)


def test_editing_moves_removes_and_can_be_undone_and_redone():
    e = O.EditList(5)
    assert not (e.changed or e.can_undo or e.can_redo)
    e.move(0, 2);  assert e.items == [1, 2, 0, 3, 4]
    e.remove(1);   assert e.items == [1, 0, 3, 4]
    e.move(3, 0);  assert e.items == [4, 1, 0, 3]
    assert e.changed and e.can_undo and not e.can_redo
    e.undo();      assert e.items == [1, 0, 3, 4]
    e.undo();      assert e.items == [1, 2, 0, 3, 4]
    assert e.can_redo
    e.redo();      assert e.items == [1, 0, 3, 4]
    e.remove(0);   assert e.items == [0, 3, 4]
    assert not e.can_redo
    e.undo(); e.undo(); e.undo()
    assert e.items == [0, 1, 2, 3, 4] and not (e.changed or e.can_undo)
    e.undo();      assert e.items == [0, 1, 2, 3, 4]
    e.move(9, 0); e.remove(9); e.move(2, 2)
    assert not (e.changed or e.can_undo)
    e.move(0, 99); assert e.items == [1, 2, 3, 4, 0]


def test_ticked_songs_move_and_go_together():
    e = O.EditList(6)
    e.move_many({1, 4}, 0);   assert e.items == [1, 4, 0, 2, 3, 5]
    e.move_many({0, 1}, 99);  assert e.items == [0, 2, 3, 5, 1, 4]
    e.move_many({4, 5}, 2);   assert e.items == [0, 2, 1, 4, 3, 5]
    e.remove_many({0, 5});    assert e.items == [2, 1, 4, 3]
    e.move_many(set(), 0);    assert e.items == [2, 1, 4, 3]
    e.undo();                 assert e.items == [0, 2, 1, 4, 3, 5]
    assert O.EditList(-3).items == []
