#!/usr/bin/env python3
from __future__ import annotations
import apply_ayu_v03 as base

def patch_deleted_state(text: str) -> str:
    text = base.replace_once(text, """    func applyDeleteMessagesWithGlobalIds(_ ids: [Int32]) {
        // An id that names no stored message names no chat: the counters that could count it are forgotten.""", """    func applyDeleteMessagesWithGlobalIds(_ ids: [Int32]) {
        // AYU_IOS_PATCH_v0_3: remote global deletions in the 13.5 replay path.
        // AYU_PERSISTENT_DELETED_v1: keep the original locally stored message.
        if AyuRuntimeSettings.keepDeletedMessages {
            AyuRuntimeSettings.markDeletedGlobalIds(ids)
            AyuRuntimeSettings.markDeletedMessageIds(transaction.messageIdsForGlobalIds(ids))
            return
        }
        // An id that names no stored message names no chat: the counters that could count it are forgotten.""", "global replay 13.5")
    return base.replace_once(text, """    func applyDeleteMessages(_ ids: [MessageId]) {
        _internal_deleteMessages(transaction: transaction, mediaBox: mediaBox, ids: ids, manualAddMessageThreadStatsDifference:""", """    func applyDeleteMessages(_ incomingIds: [MessageId]) {
        let retainedIds = AyuRuntimeSettings.keepDeletedMessages ? incomingIds.filter {
            $0.namespace == Namespaces.Message.Cloud && $0.peerId.namespace != Namespaces.Peer.SecretChat
        } : []
        AyuRuntimeSettings.markDeletedMessageIds(retainedIds)
        let retainedSet = Set(retainedIds)
        let ids = incomingIds.filter { !retainedSet.contains($0) }
        guard !ids.isEmpty else { return }
        _internal_deleteMessages(transaction: transaction, mediaBox: mediaBox, ids: ids, manualAddMessageThreadStatsDifference:""", "full replay 13.5")

base.patch_deleted_state = patch_deleted_state

if __name__ == "__main__":
    base.main()
