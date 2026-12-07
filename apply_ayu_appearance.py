#!/usr/bin/env python3
"""Visual-only account appearance, on top of the existing chat theme overlay."""
import sys
from pathlib import Path

MARK = "AYU_CUSTOM_APPEARANCE_v1"


def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError(f"appearance anchor missing/ambiguous: {old[:120]!r}")
    return s.replace(old, new, 1)


def user_appearance(s):
    s = once(s, "                    peer: peer,\n                    gifts: gifts,", "                    peer: AyuAdsSettings.displayPeer(peer, account: context.account.peerId.toInt64()),\n                    gifts: gifts,")
    s = once(s, "            if resolvedState.changes.isEmpty {\n                self.environment?.controller()?.dismiss()", """            // AYU_CUSTOM_APPEARANCE_v1: do not purchase gifts or update remote account data.
            if AyuAdsSettings.localChatThemes {
                if !resolvedState.changes.isEmpty {
                    AyuAdsSettings.setVisualAppearance(account: component.context.account.peerId.toInt64(), nameColor: resolvedState.nameColor, profileColor: resolvedState.profileColor, replyFileId: resolvedState.replyFileId, backgroundFileId: resolvedState.backgroundFileId, emojiStatus: resolvedState.emojiStatus)
                }
                self.environment?.controller()?.dismiss()
                return
            }
            if resolvedState.changes.isEmpty {
                self.environment?.controller()?.dismiss()""")
    s = once(s, "            if let gift = selectedGift, let resellAmounts", "            if !AyuAdsSettings.localChatThemes, let gift = selectedGift, let resellAmounts")
    return s


def themes(s):
    if s.count("AyuAdsSettings.unlockPremiumIcons") != 3:
        raise RuntimeError("expected existing icon overlay")
    s = s.replace("AyuAdsSettings.unlockPremiumIcons", "(AyuAdsSettings.unlockPremiumIcons || AyuAdsSettings.localChatThemes)")
    s = once(s, "        context.engine.data.subscribe(TelegramEngine.EngineData.Item.Peer.Peer(id: context.account.peerId))\n    )", """        (combineLatest(context.engine.data.subscribe(TelegramEngine.EngineData.Item.Peer.Peer(id: context.account.peerId)), AyuAdsSettings.appearanceChanged)
        |> map { peer, _ in AyuAdsSettings.displayPeer(peer, account: context.account.peerId.toInt64()) })
    )""")
    s = once(s, "        let _ = applyTheme(accountManager: context.sharedContext.accountManager, account: context.account, theme: cloudTheme).start()", """        // AYU_CUSTOM_APPEARANCE_v1
        if !AyuAdsSettings.localChatThemes {
            let _ = applyTheme(accountManager: context.sharedContext.accountManager, account: context.account, theme: cloudTheme).start()
        }""")
    return s


def header(s):
    return once(s, "        var peer = peer\n", "        // AYU_CUSTOM_APPEARANCE_v1\n        var peer = AyuAdsSettings.displayPeer(peer, account: self.context.account.peerId.toInt64())\n")


def profile(s):
    return once(s, "        guard let peer = data.peer, case let .user(user) = peer else {", "        // AYU_CUSTOM_APPEARANCE_v1\n        guard let peer = AyuAdsSettings.displayPeer(data.peer, account: context.account.peerId.toInt64()), case let .user(user) = peer else {")


def profile_files(s):
    return once(s, "        let markFiles = await profileFirstValue(context.engine.stickers.resolveInlineStickersLocal(fileIds: ProfileScreenInitialData.markFileIds(peer: firstData.peer)))", "        // AYU_CUSTOM_APPEARANCE_v1\n        let markFiles = await profileFirstValue(context.engine.stickers.resolveInlineStickersLocal(fileIds: ProfileScreenInitialData.markFileIds(peer: AyuAdsSettings.displayPeer(firstData.peer, account: context.account.peerId.toInt64()))))")


def bubble(s):
    return once(s, "            effectiveAuthor = nil\n        }\n        if isEphemeralBroadcastMessage", "            effectiveAuthor = nil\n        }\n        // AYU_CUSTOM_APPEARANCE_v1\n        effectiveAuthor = AyuAdsSettings.displayRawPeer(effectiveAuthor, account: item.context.account.peerId.toInt64())\n        if isEphemeralBroadcastMessage")


def reply(s):
    return once(s, "            var giftEmojiFileId: Int64?\n            switch author?.nameColor", "            // AYU_CUSTOM_APPEARANCE_v1\n            author = AyuAdsSettings.displayRawPeer(author, account: arguments.context.account.peerId.toInt64())\n            var giftEmojiFileId: Int64?\n            switch author?.nameColor")


BASE = "submodules/TelegramUI/Components/"
PATCHES = {
    BASE + "Settings/PeerNameColorScreen/Sources/UserApperanceScreen.swift": user_appearance,
    "submodules/SettingsUI/Sources/Themes/ThemeSettingsController.swift": themes,
    BASE + "PeerInfo/PeerInfoScreen/Sources/PeerInfoHeaderNode.swift": header,
    BASE + "PeerInfo/ProfileScreen/Sources/ProfileSnapshotAdapter.swift": profile,
    BASE + "PeerInfo/ProfileScreen/Sources/ProfileScreenInitialData.swift": profile_files,
    BASE + "Chat/ChatMessageBubbleItemNode/Sources/ChatMessageBubbleItemNode.swift": bubble,
    BASE + "Chat/ChatMessageReplyInfoNode/Sources/ChatMessageReplyInfoNode.swift": reply,
}


def apply(root):
    for relative, transform in PATCHES.items():
        path = root / relative
        s = path.read_text(encoding="utf-8")
        if MARK not in s:
            result = transform(s)
            assert result.count(MARK) == 1
            path.write_text(result, encoding="utf-8")
        elif s.count(MARK) != 1:
            raise RuntimeError(f"duplicate appearance overlay: {relative}")
        print(f"Appearance: {relative}")


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
