#!/usr/bin/env python3
"""Keep locally retained deleted cloud messages through server history reconciliation.

Preserve explicitly marked rows in the normal and thread validators; do not
globally disable Postbox deletion (manual deletion and secret chats stay native).
Also guard remote deletion replay; deliberate history clearing remains native.
"""
import argparse
from pathlib import Path

MARK = "AYU_PERSISTENT_DELETED_v1"
CORE = "submodules/TelegramCore/Sources/"

def once(s, old, new, label):
    n = s.count(old)
    if n != 1:
        raise RuntimeError(f"{label}: expected exactly one anchor, found {n}")
    return s.replace(old, new, 1)

def validation(s):
    # Confirmed local markers only. A failed getMessages request is not proof
    # of deletion and must not create spurious deleted marks.
    s = once(s, """                                    _internal_deleteMessages(transaction: transaction, mediaBox: postbox.mediaBox, ids: [id])
                                    Logger.shared.log("HistoryValidation", "deleting message \\(id) in \\(id.peerId)")""", r'''                                    // AYU_PERSISTENT_DELETED_v1: do not discard a locally retained row.
                                    if ayuPreserveDuringHistoryValidation(transaction: transaction, id: id, channelPts: channelPts) {
                                        continue
                                    }
                                    _internal_deleteMessages(transaction: transaction, mediaBox: postbox.mediaBox, ids: [id])
                                    Logger.shared.log("HistoryValidation", "deleting message \(id) in \(id.peerId)")''', "history validation")
    s = once(s, """                            _internal_deleteMessages(transaction: transaction, mediaBox: postbox.mediaBox, ids: [id])
                            Logger.shared.log("HistoryValidation", "deleting thread message \\(id) in \\(id.peerId)")""", r'''                            if ayuPreserveDuringHistoryValidation(transaction: transaction, id: id, channelPts: channelPts) {
                                continue
                            }
                            _internal_deleteMessages(transaction: transaction, mediaBox: postbox.mediaBox, ids: [id])
                            Logger.shared.log("HistoryValidation", "deleting thread message \(id) in \(id.peerId)")''', "thread validation")
    s = once(s, """                // The server no longer has it, whatever the view's tag (I-1: untagging it kept a ghost, stamped).
                _internal_deleteMessages(transaction: transaction, mediaBox: postbox.mediaBox, ids: [id])""", """                // The server no longer has it, whatever the view's tag (I-1: untagging it kept a ghost, stamped).
                if ayuPreserveDuringHistoryValidation(transaction: transaction, id: id, channelPts: pts) {
                    continue
                }
                _internal_deleteMessages(transaction: transaction, mediaBox: postbox.mediaBox, ids: [id])""", "SyncCore validation")
    # Keep the validation version current to prevent a permanently stale
    # retained channel message from triggering repeated history fetches.
    return s + r'''

private func ayuPreserveDuringHistoryValidation(transaction: Transaction, id: MessageId, channelPts: Int32?) -> Bool {
    guard AyuRuntimeSettings.keepDeletedMessages, id.namespace == Namespaces.Message.Cloud,
          id.peerId.namespace != Namespaces.Peer.SecretChat, AyuRuntimeSettings.isDeleted(id),
          transaction.getMessage(id) != nil else {
        return false
    }
    if let channelPts {
        transaction.updateMessage(id, update: { currentMessage in
            var attributes = currentMessage.attributes.filter { !($0 is ChannelMessageStateVersionAttribute) }
            attributes.append(ChannelMessageStateVersionAttribute(pts: channelPts))
            var forward: StoreMessageForwardInfo?
            if let info = currentMessage.forwardInfo {
                forward = StoreMessageForwardInfo(authorId: info.author?.id, sourceId: info.source?.id, sourceMessageId: info.sourceMessageId, date: info.date, authorSignature: info.authorSignature, psaType: info.psaType, flags: info.flags)
            }
            return .update(StoreMessage(id: currentMessage.id, customStableId: nil, globallyUniqueId: currentMessage.globallyUniqueId, groupingKey: currentMessage.groupingKey, threadId: currentMessage.threadId, timestamp: currentMessage.timestamp, flags: StoreMessageFlags(currentMessage.flags), tags: currentMessage.tags, globalTags: currentMessage.globalTags, localTags: currentMessage.localTags, forwardInfo: forward, authorId: currentMessage.author?.id, text: currentMessage.text, attributes: attributes, media: currentMessage.media))
        })
    }
    return true
}
'''

def replay(s):
    s = once(s, """            case let .DeleteMessagesWithGlobalIds(ids):
                var resourceIds: [MediaResourceId] = []""", """            case let .DeleteMessagesWithGlobalIds(ids):
                // AYU_PERSISTENT_DELETED_v1: catch remote replay paths missed by
                // the earlier update-interpreter hooks.
                if AyuRuntimeSettings.keepDeletedMessages {
                    AyuRuntimeSettings.markDeletedGlobalIds(ids)
                    continue
                }
                var resourceIds: [MediaResourceId] = []""", "global replay")
    s = once(s, """            case let .DeleteMessages(ids):
                _internal_deleteMessages(transaction: transaction, mediaBox: mediaBox, ids: ids, manualAddMessageThreadStatsDifference:""", """            case let .DeleteMessages(ids):
                let retainedIds = AyuRuntimeSettings.keepDeletedMessages ? ids.filter {
                    $0.namespace == Namespaces.Message.Cloud && $0.peerId.namespace != Namespaces.Peer.SecretChat
                } : []
                AyuRuntimeSettings.markDeletedMessageIds(retainedIds)
                let retainedSet = Set(retainedIds)
                let ids = ids.filter { !retainedSet.contains($0) }
                _internal_deleteMessages(transaction: transaction, mediaBox: mediaBox, ids: ids, manualAddMessageThreadStatsDifference:""", "full replay")
    return s

def apply(path, transform):
    source = path.read_text(encoding="utf-8")
    if MARK in source:
        if source.count(MARK) != 1:
            raise RuntimeError(f"Duplicated marker: {path}")
        return
    updated = transform(source)
    if updated.count(MARK) != 1:
        raise RuntimeError(f"Missing marker: {path}")
    path.write_text(updated, encoding="utf-8")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("telegram_repo", type=Path)
    root = parser.parse_args().telegram_repo.resolve()
    apply(root / (CORE + "State/HistoryViewStateValidation.swift"), validation)
    replay_source = (root / (CORE + "State/Sync/StateReplay+Messages.swift")).read_text(encoding="utf-8")
    if MARK not in replay_source or "let retainedSet = Set(retainedIds)" not in replay_source:
        raise RuntimeError("Missing 13.5 replay protection")
    print("[ayu-persistent-deleted] protected remote replay and history validation")

if __name__ == "__main__":
    main()
