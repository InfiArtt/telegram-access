"""Each account added after the first keeps its login and files in a folder of its own, in the order added."""

from telegramAccess import dataFolder


def test_accounts_are_added_in_order_and_removed(tmp_path):
    root = str(tmp_path)
    assert dataFolder.extraAccounts(root) == []
    first = dataFolder.newAccountFolder(root, 1000.0)
    second = dataFolder.newAccountFolder(root, 1000.0)
    assert dataFolder.extraAccounts(root) == [first, second]
    dataFolder.writeSession(second, "login")
    assert dataFolder.readSession(second) == "login"
    assert dataFolder.readSession(root) == ""
    dataFolder.removeAccountFolder(first)
    assert dataFolder.extraAccounts(root) == [second]
