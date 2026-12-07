import Foundation
import Postbox
import SwiftSignalKit

/// Client-side Premium helpers for the AyuGram iOS fork.
/// These options do not change Telegram's server-side Premium state.
public enum AyuAdsSettings {
    private static let hideAdsKey = "com.nomadvorga.telegram.ayu.v03.hideAds"
    private static let unlockPremiumIconsKey = "com.nomadvorga.telegram.ayu.v03.unlockPremiumIcons"

    private static let initialHideAds = UserDefaults.standard.bool(forKey: hideAdsKey)
    private static let initialUnlockPremiumIcons = UserDefaults.standard.bool(forKey: unlockPremiumIconsKey)

    private static let hideAdsState = Atomic<Bool>(value: initialHideAds)
    private static let hideAdsPromise = ValuePromise<Bool>(initialHideAds, ignoreRepeated: true)
    private static let unlockPremiumIconsState = Atomic<Bool>(value: initialUnlockPremiumIcons)

    public static var hideAds: Bool {
        return hideAdsState.with { $0 }
    }

    /// Used by already-open chat / gallery ad contexts so enabling the toggle
    /// hides sponsored messages immediately, without requiring a relaunch.
    public static var hideAdsSignal: Signal<Bool, NoError> {
        return hideAdsPromise.get()
    }

    public static func setHideAds(_ value: Bool) {
        UserDefaults.standard.set(value, forKey: hideAdsKey)
        _ = hideAdsState.modify { _ in value }
        hideAdsPromise.set(value)
    }

    public static var unlockPremiumIcons: Bool {
        return unlockPremiumIconsState.with { $0 }
    }

    public static func setUnlockPremiumIcons(_ value: Bool) {
        UserDefaults.standard.set(value, forKey: unlockPremiumIconsKey)
        _ = unlockPremiumIconsState.modify { _ in value }
    }
    private static let localChatThemesKey = "com.nomadvorga.telegram.ayu.localChatThemes"
    private static let localThemeRevision = ValuePromise<Int>(0, ignoreRepeated: false)
    private static let localThemeRevisionValue = Atomic<Int>(value: 0)

    public static var localChatThemes: Bool {
        return UserDefaults.standard.bool(forKey: localChatThemesKey)
    }

    public static func setLocalChatThemes(_ value: Bool) {
        UserDefaults.standard.set(value, forKey: localChatThemesKey)
        notifyLocalThemeChanged()
    }

    private static func notifyLocalThemeChanged() {
        let revision = localThemeRevisionValue.modify { $0 &+ 1 }
        localThemeRevision.set(revision)
    }

    private static func localThemeKey(account: Int64, peer: Int64) -> String {
        return localChatThemesKey + ".\(account).\(peer)"
    }

    public static func localTheme(account: Int64, peer: Int64) -> ChatTheme? {
        guard localChatThemes, let data = UserDefaults.standard.data(forKey: localThemeKey(account: account, peer: peer)) else { return nil }
        return try? JSONDecoder().decode(ChatTheme.self, from: data)
    }

    public static func localThemeSignal(account: Int64, peer: Int64) -> Signal<ChatTheme?, NoError> {
        return localThemeRevision.get()
        |> map { _ in localTheme(account: account, peer: peer) }
        |> distinctUntilChanged
    }

    public static func setLocalTheme(account: Int64, peer: Int64, theme: ChatTheme?) {
        let key = localThemeKey(account: account, peer: peer)
        if let theme, let data = try? JSONEncoder().encode(theme) {
            UserDefaults.standard.set(data, forKey: key)
        } else {
            UserDefaults.standard.removeObject(forKey: key)
        }
        notifyLocalThemeChanged()
    }
    // Visual overrides never replace the account's server-backed Postbox data.
    private struct VisualAppearance: Codable {
        let nameColorRaw: Int32?
        let collectible: PeerCollectibleColor?
        let profileColorRaw: Int32?
        let replyFileId: Int64?
        let backgroundFileId: Int64?
        let emojiStatus: PeerEmojiStatus?
    }

    private static let visualAppearanceKey = "com.nomadvorga.telegram.ayu.visualAppearance.v1"
    private static let visualAppearances = Atomic<[String: VisualAppearance]>(value: {
        guard let data = UserDefaults.standard.data(forKey: visualAppearanceKey) else { return [:] }
        return (try? JSONDecoder().decode([String: VisualAppearance].self, from: data)) ?? [:]
    }())

    public static var appearanceChanged: Signal<Int, NoError> {
        return localThemeRevision.get()
    }

    public static func setVisualAppearance(account: Int64, nameColor: PeerColor, profileColor: PeerNameColor?, replyFileId: Int64?, backgroundFileId: Int64?, emojiStatus: PeerEmojiStatus?) {
        let rawColor: Int32?
        let collectible: PeerCollectibleColor?
        switch nameColor {
        case let .preset(color):
            rawColor = color.rawValue
            collectible = nil
        case let .collectible(color):
            rawColor = nil
            collectible = color
        }
        let appearance = VisualAppearance(nameColorRaw: rawColor, collectible: collectible, profileColorRaw: profileColor?.rawValue, replyFileId: replyFileId, backgroundFileId: backgroundFileId, emojiStatus: emojiStatus)
        let snapshot = visualAppearances.modify { state in
            var state = state
            state[String(account)] = appearance
            return state
        }
        if let data = try? JSONEncoder().encode(snapshot) {
            UserDefaults.standard.set(data, forKey: visualAppearanceKey)
        }
        notifyLocalThemeChanged()
    }

    private static func styledUser(_ user: TelegramUser, account: Int64) -> TelegramUser {
        guard localChatThemes, user.id.toInt64() == account,
              let appearance = visualAppearances.with({ $0[String(account)] }) else { return user }
        let color: PeerColor
        if let collectible = appearance.collectible {
            color = .collectible(collectible)
        } else {
            color = .preset(PeerNameColor(rawValue: appearance.nameColorRaw ?? 0))
        }
        return user.withUpdatedNameColor(color)
            .withUpdatedProfileColor(appearance.profileColorRaw.map { PeerNameColor(rawValue: $0) })
            .withUpdatedBackgroundEmojiId(appearance.replyFileId)
            .withUpdatedProfileBackgroundEmojiId(appearance.backgroundFileId)
            .withUpdatedEmojiStatus(appearance.emojiStatus)
    }

    public static func displayPeer(_ peer: EnginePeer?, account: Int64) -> EnginePeer? {
        guard case let .user(user)? = peer else { return peer }
        return .user(styledUser(user, account: account))
    }

    public static func displayRawPeer(_ peer: Peer?, account: Int64) -> Peer? {
        guard let user = peer as? TelegramUser else { return peer }
        return styledUser(user, account: account)
    }

}
