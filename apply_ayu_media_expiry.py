#!/usr/bin/env python3
"""Finite-lifetime cloud media history and explicit photo save in repeat-photo mode."""
import argparse
from pathlib import Path

MARK = "AYU_MEDIA_EXPIRY_v1"
CORE = "submodules/TelegramCore/Sources/"

def once(s, a, b, label):
    if s.count(a) != 1:
        raise RuntimeError(f"{label}: expected 1 anchor, found {s.count(a)}")
    return s.replace(a, b, 1)

def autoremove(s):
    s = once(s, "private typealias SignalKitTimer = SwiftSignalKit.Timer\n", r'''private typealias SignalKitTimer = SwiftSignalKit.Timer

// AYU_MEDIA_EXPIRY_v1: finite TTL media only, independent of view-once mode.
func ayuCanKeepFiniteMedia(_ message: Message) -> Bool {
    guard AyuRuntimeSettings.keepDeletedMessages,
          message.id.namespace == Namespaces.Message.Cloud,
          message.id.peerId.namespace != Namespaces.Peer.SecretChat,
          !message.isCopyProtected(),
          let ttl = message.minAutoremoveOrClearTimeout, ttl > 0, ttl != viewOnceTimeout else {
        return false
    }
    return message.media.contains(where: { $0 is TelegramMediaImage || $0 is TelegramMediaFile })
}

func ayuKeepExpiredMedia(transaction: Transaction, message: Message) -> Bool {
    guard ayuCanKeepFiniteMedia(message) else { return false }
    transaction.updateMessage(message.id, update: { currentMessage in
        var forward: StoreMessageForwardInfo?
        if let info = currentMessage.forwardInfo {
            forward = StoreMessageForwardInfo(authorId: info.author?.id, sourceId: info.source?.id, sourceMessageId: info.sourceMessageId, date: info.date, authorSignature: info.authorSignature, psaType: info.psaType, flags: info.flags)
        }
        // Remove timestamp attributes to consume the scheduled operation.
        let attributes = currentMessage.attributes.filter {
            !($0 is AutoclearTimeoutMessageAttribute) && !($0 is AutoremoveTimeoutMessageAttribute)
        }
        return .update(StoreMessage(id: currentMessage.id, customStableId: nil, globallyUniqueId: currentMessage.globallyUniqueId, groupingKey: currentMessage.groupingKey, threadId: currentMessage.threadId, timestamp: currentMessage.timestamp, flags: StoreMessageFlags(currentMessage.flags), tags: currentMessage.tags, globalTags: currentMessage.globalTags, localTags: currentMessage.localTags, forwardInfo: forward, authorId: currentMessage.author?.id, text: currentMessage.text, attributes: attributes, media: currentMessage.media))
    })
    AyuRuntimeSettings.markDeletedMessageIds([message.id])
    return true
}
''', "expiry helper")
    return once(s, """                    if let message = transaction.getMessage(entry.messageId) {
                        if message.id.peerId.namespace == Namespaces.Peer.SecretChat || isRemove {""", """                    if let message = transaction.getMessage(entry.messageId) {
                        if ayuKeepExpiredMedia(transaction: transaction, message: message) {
                            return
                        }
                        if message.id.peerId.namespace == Namespaces.Peer.SecretChat || isRemove {""", "local expiry")

def remote(s):
    return once(s, """func markMessageContentAsConsumedRemotely(transaction: Transaction, messageId: MessageId, consumeDate: Int32?) {
    if let message = transaction.getMessage(messageId) {
        var updateMessage = false""", """func markMessageContentAsConsumedRemotely(transaction: Transaction, messageId: MessageId, consumeDate: Int32?) {
    if let message = transaction.getMessage(messageId) {
        // AYU_MEDIA_EXPIRY_v1: handle elapsed remote consume updates before
        // they replace the media with an expired placeholder.
        if ayuCanKeepFiniteMedia(message), let ttl = message.minAutoremoveOrClearTimeout,
           let start = consumeDate ?? message.autoclearAttribute?.countdownBeginTime ?? message.autoremoveAttribute?.countdownBeginTime,
           Int64(start) + Int64(ttl) <= Int64(Date().timeIntervalSince1970),
           ayuKeepExpiredMedia(transaction: transaction, message: message) {
            return
        }
        var updateMessage = false""", "remote expiry")

def edits(s):
    return once(s, """                    var updatedMedia = message.media
                    if let previousPaidContent = previousMessage.media.first(where: { $0 is TelegramMediaPaidContent })""", """                    var updatedMedia = message.media
                    // AYU_MEDIA_EXPIRY_v1: retain finite-lifetime cloud media
                    // when a server edit supplies an expired placeholder.
                    if AyuRuntimeSettings.keepDeletedMessages,
                       previousMessage.id.namespace == Namespaces.Message.Cloud,
                       previousMessage.id.peerId.namespace != Namespaces.Peer.SecretChat,
                       !previousMessage.isCopyProtected(),
                       updatedMedia.contains(where: { $0 is TelegramMediaExpiredContent }),
                       previousMessage.media.contains(where: { $0 is TelegramMediaImage || $0 is TelegramMediaFile }),
                       ayuCanKeepFiniteMedia(previousMessage) || (previousMessage.minAutoremoveOrClearTimeout == nil && AyuRuntimeSettings.isDeleted(previousMessage.id)) {
                        updatedMedia = previousMessage.media
                        updatedAttributes.removeAll(where: { $0 is AutoclearTimeoutMessageAttribute || $0 is AutoremoveTimeoutMessageAttribute })
                        AyuRuntimeSettings.markDeletedMessageIds([previousMessage.id])
                    }
                    if let previousPaidContent = previousMessage.media.first(where: { $0 is TelegramMediaPaidContent })""", "server media replacement")

def menu(s):
    return once(s, "        if resourceAvailable, !message.containsSecretMedia && !isCopyProtected {\n", r'''        // AYU_MEDIA_EXPIRY_v1: explicit Photos save in repeat-photo mode.
        if AyuRuntimeSettings.keepViewOncePhotos, !isCopyProtected,
           message.id.namespace == Namespaces.Message.Cloud,
           message.id.peerId.namespace == Namespaces.Peer.CloudUser,
           message.minAutoremoveOrClearTimeout == viewOnceTimeout,
           let image = message.effectiveMedia.first(where: { $0 is TelegramMediaImage }) as? TelegramMediaImage {
            actions.append(.action(ContextMenuActionItem(text: "Сохранить фото", icon: { theme in
                return generateTintedImage(image: UIImage(bundleImageName: "Chat/Context Menu/Save"), color: theme.actionSheet.primaryTextColor)
            }, action: { _, f in
                let _ = (saveToCameraRoll(context: context, userLocation: .peer(message.id.peerId), mediaReference: ImageMediaReference.message(message: MessageReference(message), media: image).abstract)
                    |> deliverOnMainQueue).startStandalone()
                f(.default)
            })))
        }
        if resourceAvailable, !message.containsSecretMedia && !isCopyProtected {
''', "save menu")

def gallery(s):
    s = once(s, "import TelegramNotices\n", "import TelegramNotices\nimport SaveToCameraRoll\n", "save import")
    s = once(s, "    @objc func donePressed() {\n", r'''    // AYU_MEDIA_EXPIRY_v1: explicit save button in the existing photo viewer.
    private func ayuSavablePhoto(_ message: Message?) -> TelegramMediaImage? {
        guard AyuRuntimeSettings.keepViewOncePhotos,
              let message, message.id.namespace == Namespaces.Message.Cloud,
              message.id.peerId.namespace == Namespaces.Peer.CloudUser,
              message.minAutoremoveOrClearTimeout == viewOnceTimeout,
              !message.isCopyProtected() else { return nil }
        return message.media.first(where: { $0 is TelegramMediaImage }) as? TelegramMediaImage
    }

    @objc private func ayuSavePhotoPressed() {
        guard let message = self.messageView?.message, let image = self.ayuSavablePhoto(message) else { return }
        let _ = (saveToCameraRoll(context: self.context, userLocation: .peer(message.id.peerId), mediaReference: ImageMediaReference.message(message: MessageReference(message), media: image).abstract)
            |> deliverOnMainQueue).startStandalone()
    }

    @objc func donePressed() {
''', "gallery save action")
    return once(s, """        if let message = message {
            if self.currentNodeMessageId != message.id {""", """        self.navigationItem.rightBarButtonItem = self.ayuSavablePhoto(message) == nil ? nil : UIBarButtonItem(title: "Сохранить", style: .plain, target: self, action: #selector(self.ayuSavePhotoPressed))
        if let message = message {
            if self.currentNodeMessageId != message.id {""", "gallery save button")

def apply(path, transform):
    s = path.read_text(encoding="utf-8")
    if MARK in s:
        if s.count(MARK) != 1:
            raise RuntimeError(f"Duplicate {MARK} in {path}")
        return
    result = transform(s)
    if result.count(MARK) != 1:
        raise RuntimeError(f"Missing {MARK} in {path}")
    path.write_text(result, encoding="utf-8")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("telegram_repo", type=Path)
    root = p.parse_args().telegram_repo.resolve()
    for path, transform in (
        (CORE + "State/ManagedAutoremoveMessageOperations.swift", autoremove),
        (CORE + "TelegramEngine/Messages/MarkMessageContentAsConsumedInteractively.swift", remote),
        (CORE + "State/AccountStateManagementUtils.swift", edits),
        ("submodules/TelegramUI/Sources/ChatInterfaceStateContextMenus.swift", menu),
        ("submodules/GalleryUI/Sources/SecretMediaPreviewController.swift", gallery),
    ):
        apply(root / path, transform)
    print("[ayu-media-expiry] patches applied")

if __name__ == "__main__":
    main()
