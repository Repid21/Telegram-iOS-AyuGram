#!/usr/bin/env python3
from __future__ import annotations

import shutil
import sys
from pathlib import Path

MARK = "AYU_UNLIMITED_PINS_v2"


def die(message: str) -> None:
    print(f"[ayu-unlimited-pins] ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        die(f"anchor '{label}' expected exactly once, found {count}")
    return text.replace(old, new, 1)


def patch_file(path: Path, transform) -> None:
    if not path.is_file():
        die(f"missing file: {path}")
    text = path.read_text(encoding="utf-8")
    if MARK in text:
        print(f"[ayu-unlimited-pins] already patched: {path}")
        return
    updated = transform(text)
    if updated == text:
        die(f"patch produced no changes: {path}")
    path.write_text(updated, encoding="utf-8")
    print(f"[ayu-unlimited-pins] patched: {path}")


def install_helper(root: Path, here: Path) -> None:
    source = here / "payload/AyuUnlimitedPins.swift"
    target = root / "submodules/TelegramCore/Sources/State/AyuUnlimitedPins.swift"
    if not source.is_file():
        die(f"missing helper payload: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    print(f"[ayu-unlimited-pins] installed helper: {target}")


def patch_toggle(text: str) -> str:
    old = """            let limitCount: Int\n            if case .root = groupId {\n                limitCount = Int(userLimitsConfiguration.maxPinnedChatCount)\n            } else {\n                limitCount = Int(userLimitsConfiguration.maxArchivedPinnedChatCount)\n            }\n"""
    new = """            // AYU_UNLIMITED_PINS_v2: runtime switch. OFF restores Telegram's\n            // normal client-side limits; ON keeps overflow pins local to this device.\n            let limitCount: Int\n            if AyuUnlimitedPins.isEnabled {\n                limitCount = Int.max\n            } else if case .root = groupId {\n                limitCount = Int(userLimitsConfiguration.maxPinnedChatCount)\n            } else {\n                limitCount = Int(userLimitsConfiguration.maxArchivedPinnedChatCount)\n            }\n"""
    return replace_once(text, old, new, "toggle-runtime-limit")


def patch_sync(text: str) -> str:
    old_initial = """    let initialRemoteItemIds = operation.previousItemIds\n    let initialRemoteItemIdsWithoutSecretChats = initialRemoteItemIds.filter { item in\n        switch item {\n            case let .peer(peerId):\n                return peerId.namespace != Namespaces.Peer.SecretChat\n        }\n    }\n"""
    new_initial = """    let initialRemoteItemIds = operation.previousItemIds\n    // AYU_UNLIMITED_PINS_v2: only the account's real server allowance participates\n    // in remote reconciliation. This also safely drains overflow after the switch is disabled.\n    let ayuServerPinnedLimit = AyuUnlimitedPins.serverLimit(transaction: transaction, accountPeerId: accountPeerId, groupId: groupId)\n    let initialRemoteItemIdsWithoutSecretChats = AyuUnlimitedPins.serverVisibleItemIds(initialRemoteItemIds, limit: ayuServerPinnedLimit)\n"""
    text = replace_once(text, old_initial, new_initial, "sync-initial-prefix")

    old_send = """                if remoteItemIds == resultingItemIds {\n                    return .complete()\n                } else {\n                    var inputDialogPeers: [Api.InputDialogPeer] = []\n                    for itemId in resultingItemIds {\n"""
    new_send = """                // AYU_UNLIMITED_PINS_v2: never send more than Telegram accepts.\n                // When unlimited pins are enabled, the remainder intentionally stays local.\n                let ayuServerResultingItemIds = AyuUnlimitedPins.serverVisibleItemIds(resultingItemIds, limit: ayuServerPinnedLimit)\n                if remoteItemIds == ayuServerResultingItemIds {\n                    return .complete()\n                } else {\n                    var inputDialogPeers: [Api.InputDialogPeer] = []\n                    for itemId in ayuServerResultingItemIds {\n"""
    text = replace_once(text, old_send, new_send, "sync-server-prefix")
    return replace_once(
        text,
        "transaction.notePinnedItemsServerWrite(groupId: groupId, itemIds: resultingItemIds)",
        "transaction.notePinnedItemsServerWrite(groupId: groupId, itemIds: ayuServerResultingItemIds)",
        "sync-server-write-mark",
    )


def patch_reset(text: str) -> str:
    old = """                setServerPinnedItemIds(transaction: transaction, groupId: .root, server: replacePinnedItemIds.map(PinnedItemId.peer), local: localPinnedItemIds, since: fetched.pinnedWriteMark)
"""
    new = """                // AYU_UNLIMITED_PINS_v2: keep the pre-reset overflow after upstream reconciliation.
                var ayuOverflowLimit: Int? = nil
                if AyuUnlimitedPins.isEnabled {
                    ayuOverflowLimit = AyuUnlimitedPins.serverLimit(transaction: transaction, accountPeerId: accountPeerId, groupId: .root)
                }
                setServerPinnedItemIds(transaction: transaction, groupId: .root, server: replacePinnedItemIds.map(PinnedItemId.peer), local: localPinnedItemIds, since: fetched.pinnedWriteMark, ayuOverflowLimit: ayuOverflowLimit)
"""
    return replace_once(text, old, new, "reset-overflow-13.5")


def patch_holes(text: str) -> str:
    old = """        setServerPinnedItemIds(transaction: transaction, groupId: groupId, server: replacePinnedItemIds.map(PinnedItemId.peer), since: pinnedWriteMark)
"""
    new = """        // AYU_UNLIMITED_PINS_v2: first-page refresh keeps local-only overflow.
        var ayuOverflowLimit: Int? = nil
        if AyuUnlimitedPins.isEnabled {
            ayuOverflowLimit = AyuUnlimitedPins.serverLimit(transaction: transaction, accountPeerId: accountPeerId, groupId: groupId)
        }
        setServerPinnedItemIds(transaction: transaction, groupId: groupId, server: replacePinnedItemIds.map(PinnedItemId.peer), since: pinnedWriteMark, ayuOverflowLimit: ayuOverflowLimit)
"""
    return replace_once(text, old, new, "holes-overflow-13.5")


def patch_server_write(text: str) -> str:
    text = replace_once(
        text,
        "since mark: Int64?) {",
        "since mark: Int64?, ayuOverflowLimit: Int? = nil) {",
        "server-write-overflow-option",
    )
    old = """    guard let queued else {
        transaction.setPinnedItemIds(groupId: groupId, itemIds: server)
        return
    }
"""
    new = """    guard let queued else {
        // AYU_UNLIMITED_PINS_v2: never treat local overflow as server state.
        // Queued edits use upstream's merge below; its base stays server-only.
        var pinned = server
        if let ayuOverflowLimit {
            let previous = local ?? transaction.getPinnedItemIds(groupId: groupId)
            let previousServerPrefix = Set(AyuUnlimitedPins.serverVisibleItemIds(previous, limit: ayuOverflowLimit))
            let localOnly = previous.filter { !previousServerPrefix.contains($0) }
            pinned = AyuUnlimitedPins.mergeRemoteWithLocalPins(remoteItemIds: server, localItemIds: localOnly)
        }
        transaction.setPinnedItemIds(groupId: groupId, itemIds: pinned)
        return
    }
"""
    return replace_once(text, old, new, "server-write-local-overflow")


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").expanduser().resolve()
    if not (root / "submodules/TelegramCore").is_dir():
        die(f"'{root}' is not TelegramMessenger/Telegram-iOS")
    here = Path(__file__).resolve().parent

    install_helper(root, here)
    patch_file(root / "submodules/TelegramCore/Sources/TelegramEngine/Peers/TogglePeerChatPinned.swift", patch_toggle)
    patch_file(root / "submodules/TelegramCore/Sources/State/ManagedSynchronizePinnedChatsOperations.swift", patch_sync)
    patch_file(root / "submodules/TelegramCore/Sources/State/PinnedChatsServerWrite.swift", patch_server_write)
    patch_file(root / "submodules/TelegramCore/Sources/State/ResetState.swift", patch_reset)
    patch_file(root / "submodules/TelegramCore/Sources/State/Holes.swift", patch_holes)

    print("[ayu-unlimited-pins] DONE")
    print("[ayu-unlimited-pins] Runtime toggle is available in AyuGram -> Chats.")


if __name__ == "__main__":
    main()
