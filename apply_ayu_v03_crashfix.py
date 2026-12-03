#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

import apply_ayu_v03_fixed as fixed
import apply_ayu_edit_history as edit_history

base = fixed.base


def patch_read_state(text: str) -> str:
    old = "func synchronizePeerReadState(network: Network, postbox: Postbox, stateManager: AccountStateManager, peerId: PeerId, push: Bool, validate: Bool) -> Signal<Never, PeerReadStateValidationError> {\n"
    return base.replace_once(text, old, old + """    // AYU_IOS_PATCH_v0_3: Ghost read suppression must remove the Postbox operation.
    let ayuAllowSendRead = push && AyuRuntimeSettings.suppressReadMessages && AyuSendPulseState.consumeReadReceipt(peerId: peerId)
    if AyuRuntimeSettings.suppressReadMessages && !ayuAllowSendRead {
        return postbox.transaction { transaction -> Void in
            transaction.confirmSynchronizedIncomingReadState(peerId)
        }
        |> castError(PeerReadStateValidationError.self)
        |> ignoreValues
    }
""", "read-crashfix-transaction-13.5")

def patch_sync_core_read_state(text: str) -> str:
    anchor = """        let signal: Signal<SyncCoreReadStateAnswer, NoError>
        if let threadId = slot.threadId {"""
    replacement = """        let signal: Signal<SyncCoreReadStateAnswer, NoError>
        // AYU_IOS_PATCH_v0_3: on the new SyncCore path, settle through its
        // native answer/commit lifecycle without submitting a network receipt.
        let ayuAllowSendRead: Bool
        if case .push = request, slot.threadId == nil, AyuRuntimeSettings.suppressReadMessages {
            ayuAllowSendRead = AyuSendPulseState.consumeReadReceipt(peerId: slot.peerId)
        } else {
            ayuAllowSendRead = false
        }
        if AyuRuntimeSettings.suppressReadMessages && !ayuAllowSendRead {
            switch request {
            case .push:
                signal = .single(.pushed(content: SyncCoreReadStateAnswerBox(.nothing)))
            case .validate:
                signal = self.postbox.transaction { transaction -> SyncCoreReadStateAnswer in
                    let mark = syncCoreReadMark(syncCoreLocalReadState(transaction: transaction, peerId: slot.peerId)?.1)
                    return .state(mark: mark, content: SyncCoreReadStateAnswerBox(.nothing))
                }
            }
        } else if let threadId = slot.threadId {"""
    return base.replace_once(text, anchor, replacement, "synccore-read-13.5")

def patch_online_pulse(text: str) -> str:
    anchor = "public func enqueueMessages(account: Account, peerId: PeerId, messages: [EnqueueMessage]) -> Signal<[MessageId?], NoError> {"
    if anchor not in text:
        base.die("enqueueMessages anchor missing")

    helper = r'''
// AYU_IOS_PATCH_v0_3: Ayu-style 200 ms online pulse when the user sends a message.
// Wait for Telegram to acknowledge online first, then keep the account online for
// 200 ms and explicitly restore offline. This prevents the old race where the
// offline request could overtake the online request on a slow connection.
private func ayuSendOnlinePulse(account: Account) {
    guard AyuRuntimeSettings.shouldPulseOnlineOnSend else {
        return
    }

    let online = account.network.request(Api.functions.account.updateStatus(offline: .boolFalse))
    |> `catch` { _ -> Signal<Api.Bool, NoError> in
        return .single(.boolFalse)
    }

    let _ = online.start(next: { _ in
        Queue.mainQueue().after(0.2) {
            guard AyuRuntimeSettings.suppressOnlineStatus else {
                return
            }
            let offline = account.network.request(Api.functions.account.updateStatus(offline: .boolTrue))
            |> `catch` { _ -> Signal<Api.Bool, NoError> in
                return .single(.boolFalse)
            }
            let _ = offline.start(next: { _ in
                AyuGhostLastSeen.recordNow()
            })
        }
    })
}

'''
    text = text.replace(anchor, helper + anchor, 1)
    text = base.replace_once(
        text,
        "    if !scheduledBatch, let transformOutgoingMessageMedia = account.transformOutgoingMessageMedia {",
        "    if !scheduledBatch { ayuSendOnlinePulse(account: account) }\n    if !scheduledBatch, let transformOutgoingMessageMedia = account.transformOutgoingMessageMedia {",
        "enqueue-pulse-call",
    )

    transaction_anchor = """func enqueueMessages(transaction: Transaction, account: Account, peerId: PeerId, messages: [(Bool, EnqueueMessage)], disableAutoremove: Bool = false, transformGroupingKeysWithPeerId: Bool = false) -> [MessageId?] {\n    /**\n"""
    transaction_replacement = """func enqueueMessages(transaction: Transaction, account: Account, peerId: PeerId, messages: [(Bool, EnqueueMessage)], disableAutoremove: Bool = false, transformGroupingKeysWithPeerId: Bool = false) -> [MessageId?] {\n    // AYU_IOS_PATCH_v0_3: sending during the explicit online pulse also marks\n    // everything currently visible in this peer as read. When Ghost suppresses\n    // receipts, arm a one-shot server-sync exception for this peer only.\n    if AyuRuntimeSettings.shouldPulseOnlineOnSend {\n        if AyuRuntimeSettings.suppressReadMessages {\n            AyuSendPulseState.armReadReceipt(peerId: peerId)\n        }\n        let ayuReadNamespace: MessageId.Namespace\n        if peerId.namespace == Namespaces.Peer.SecretChat {\n            ayuReadNamespace = Namespaces.Message.SecretIncoming\n        } else {\n            ayuReadNamespace = Namespaces.Message.Cloud\n        }\n        if let index = transaction.getTopPeerMessageIndex(peerId: peerId, namespace: ayuReadNamespace) {\n            let _ = transaction.applyInteractiveReadMaxIndex(index)\n        }\n    }\n\n    /**\n"""
    return base.replace_once(text, transaction_anchor, transaction_replacement, "enqueue-read-on-send")


# Keep the corrected deleted-message patch from apply_ayu_v03_fixed.py, replace
# the old read suppression with the transaction-safe version, and replace the
# old fire-and-forget pulse with a sequenced pulse + read-on-send implementation.
base.patch_read_state = patch_read_state
base.patch_online_pulse = patch_online_pulse



def register_legacy_postbox_dependencies(repo: Path) -> None:
    # Telegram 13.5 checks these lists before compilation. Keep the exception
    # limited to the four existing Ayu call sites; never disable the checker.
    components = "submodules/TelegramUI/Components/"
    importers = (
        components + "Chat/ChatMessageDateAndStatusNode/Sources/ChatMessageDateAndStatusNode.swift",
        components + "PeerInfo/PeerInfoScreen/Sources/AyuProfileFieldCache.swift",
    )
    accessors = (
        components + "PeerInfo/PeerInfoScreen/Sources/AyuSettingsController.swift",
        "submodules/TelegramUI/Sources/ChatControllerForwardMessages.swift",
    )
    for name, additions in (
        ("AllowedImporters.txt", importers),
        ("AllowedPostboxAccess.txt", accessors),
    ):
        path = repo / "submodules/Postbox" / name
        lines = path.read_text(encoding="utf-8").splitlines()
        header = [line for line in lines if not line.strip() or line.lstrip().startswith("#")]
        entries = {line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")}
        entries.update(additions)
        path.write_text("\n".join(header + sorted(entries)) + "\n", encoding="utf-8")

    # The two components import Postbox types, so declare the direct
    # dependency instead of relying on TelegramCore's transitive imports.
    for module in (
        components + "Chat/ChatMessageDateAndStatusNode",
        components + "PeerInfo/PeerInfoScreen",
    ):
        path = repo / module / "BUILD"
        text = path.read_text(encoding="utf-8")
        dependency = '        "//submodules/Postbox",\n'
        if dependency not in text:
            anchor = '        "//submodules/TelegramCore",\n'
            if text.count(anchor) != 1:
                raise RuntimeError(f"Unexpected TelegramCore dependency in {path}")
            path.write_text(text.replace(anchor, anchor + dependency, 1), encoding="utf-8")
    # Bazel also restricts Postbox dependencies at the package level.
    # Extend only its existing production-client group, not global visibility.
    path = repo / "submodules/Postbox/BUILD"
    text = path.read_text(encoding="utf-8")
    group_start = '    name = "clients",\n    packages = [\n'
    if text.count(group_start) != 1:
        raise RuntimeError(f"Unexpected Postbox clients group in {path}")
    start = text.index(group_start) + len(group_start)
    end = text.index("    ],", start)
    entries = text[start:end].splitlines()
    for module in (
        components + "Chat/ChatMessageDateAndStatusNode",
        components + "PeerInfo/PeerInfoScreen",
    ):
        entry = f'        "//{module}",'
        if entry not in entries:
            entries.append(entry)
    updated = text[:start] + "\n".join(sorted(entries)) + "\n" + text[end:]
    if updated != text:
        path.write_text(updated, encoding="utf-8")
    print("[ayu-13.5] Registered scoped Postbox compatibility dependencies")


if __name__ == "__main__":
    repo = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    repo = repo.expanduser().resolve()
    here = Path(__file__).resolve().parent
    base.install_payload(
        here / "payload" / "AyuSendPulseState.swift",
        repo / "submodules/TelegramCore/Sources/State/AyuSendPulseState.swift",
        "send-pulse state",
    )
    base.main()
    base.patch_file(repo / "submodules/TelegramCore/Sources/State/Core/SyncCoreReadStateExecutors.swift", patch_sync_core_read_state)
    edit_history.apply(repo)
    register_legacy_postbox_dependencies(repo)
