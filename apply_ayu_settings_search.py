#!/usr/bin/env python3
"""Final Telegram 13.5 overlay: settings search and device-only chat themes."""
from pathlib import Path
import sys

MARK = "AYU_SEARCH_AND_LOCAL_THEMES_v1"
PEER = "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/"

def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError(f"Expected one anchor, found {s.count(old)}: {old[:100]}")
    return s.replace(old, new, 1)

def settings(s):
    s = once(s, "private enum AyuSettingsPage {", "// " + MARK + "\nprivate enum AyuSettingsPage: Equatable {")
    s = once(s, """    let openPage: (AyuSettingsPage) -> Void

    init(openPage: @escaping (AyuSettingsPage) -> Void) {
        self.openPage = openPage
    }""", """    let navigate: (AyuSettingsPage, Int32?) -> Void
    let updateSearch: (String) -> Void

    init(navigate: @escaping (AyuSettingsPage, Int32?) -> Void, updateSearch: @escaping (String) -> Void) {
        self.navigate = navigate
        self.updateSearch = updateSearch
    }

    func openPage(_ page: AyuSettingsPage) {
        self.navigate(page, nil)
    }""")
    s = once(s, "private enum AyuRootEntry: ItemListNodeEntry {", """private enum AyuRootEntry: ItemListNodeEntry {
    case search(String)
    case match(Int32, AyuSettingsPage, Int32, String, String)
    case noMatches""")
    s = once(s, "        case .header: return 0", """        case .search: return -1
        case let .match(id, _, _, _, _): return id
        case .noMatches: return 999
        case .header: return 0""")
    s = once(s, """        case .header:
            return ItemListSectionHeaderItem""", """        case let .search(query):
            return ItemListSingleLineInputItem(presentationData: presentationData, systemStyle: .glass, title: NSAttributedString(string: ""), text: query, placeholder: "Поиск настроек", type: .regular(capitalization: false, autocorrection: false), spacing: 0.0, sectionId: self.section, textUpdated: { arguments.updateSearch($0) }, action: {})
        case let .match(_, page, entry, title, category):
            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, title: title, label: category, sectionId: self.section, style: .blocks, action: { arguments.navigate(page, entry) })
        case .noMatches:
            return ItemListTextItem(presentationData: presentationData, text: .markdown("Ничего не найдено"), sectionId: self.section)
        case .header:
            return ItemListSectionHeaderItem""")
    s = once(s, ".header,\n        .ghost(snapshot.master)", ".search(\"\"),\n        .header,\n        .ghost(snapshot.master)")
    s = once(s, "    case premiumIcons(Bool)\n", "    case premiumIcons(Bool)\n    case localChatThemes(Bool)\n    case localThemesInfo\n")
    s = once(s, ".premiumHeader, .hideAds, .premiumIcons, .localVoiceTranscription:", ".premiumHeader, .hideAds, .premiumIcons, .localVoiceTranscription, .localChatThemes, .localThemesInfo:")
    s = once(s, "        case .localVoiceTranscription: return 53", "        case .localVoiceTranscription: return 53\n        case .localChatThemes: return 54\n        case .localThemesInfo: return 55")
    s = once(s, "    let updatePremiumIcons: (Bool) -> Void", "    let updatePremiumIcons: (Bool) -> Void\n    let updateLocalChatThemes: (Bool) -> Void")
    s = once(s, "        updatePremiumIcons: @escaping (Bool) -> Void,", "        updatePremiumIcons: @escaping (Bool) -> Void,\n        updateLocalChatThemes: @escaping (Bool) -> Void,")
    s = once(s, "        self.updatePremiumIcons = updatePremiumIcons", "        self.updatePremiumIcons = updatePremiumIcons\n        self.updateLocalChatThemes = updateLocalChatThemes")
    s = once(s, "        case let .premiumIcons(value):", """        case .localThemesInfo:
            return ItemListTextItem(presentationData: presentationData, text: .markdown("Включи и выбери тему в меню нужного чата. Она видна только на этом устройстве. Выключение возвращает серверное оформление."), sectionId: self.section)
        case let .localChatThemes(value):
            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: "Кастомные темы чатов (локально)", value: value, sectionId: self.section, style: .blocks, updated: { arguments.updateLocalChatThemes($0) })
        case let .premiumIcons(value):""")
    s = once(s, "            .localVoiceTranscription(snapshot.localVoiceTranscription)", "            .localVoiceTranscription(snapshot.localVoiceTranscription),\n            .localChatThemes(AyuAdsSettings.localChatThemes),\n            .localThemesInfo")
    s = once(s, "        updateUnlimitedPins: { value in", """        updateLocalChatThemes: { value in
            AyuAdsSettings.setLocalChatThemes(value)
            bump()
        },
        updateUnlimitedPins: { value in""")
    s = once(s, "label: \"Реклама и иконки\"", "label: \"Темы, реклама и иконки\"")
    s = once(s, "page: AyuSettingsPage) -> ViewController", "page: AyuSettingsPage, searchEntryId: Int32? = nil) -> ViewController")
    s = once(s, "entries: ayuPageEntries(page, snapshot: AyuRuntimeSettings.snapshot),", "entries: ayuPageEntries(page, snapshot: AyuRuntimeSettings.snapshot).filter { searchEntryId == nil || $0.stableId == searchEntryId },")
    # Index is deliberately kept adjacent to the real entry IDs and verified in CI.
    index = [
        ("ghost", "Режим призрака", [(1,"Режим призрака","ghost невидимка"),(2,"Не читать сообщения","прочитано галочки"),(3,"Анонимный просмотр историй","сторис stories"),(4,"Скрывать онлайн","статус online"),(5,"Скрывать «печатает…»","typing"),(6,"Онлайн на 0,2 с при отправке","импульс")]),
        ("messages","Сообщения",[(21,"Сохранять удалённые сообщения","удаление антиdelete"),(22,"Показывать метку удаления","удаленные"),(23,"Стиль метки","удаленные"),(24,"Цвет метки","удаленные"),(25,"Очистить метки удалённых","удаление"),(41,"Сохранять историю изменений","редактирование edit history"),(42,"Очистить историю изменений","редактирование"),(46,"Повторно открывать одноразовые фото","медиа просмотр")]),
        ("premium","Клиентский Premium",[(51,"Отключить рекламу","adblock ads"),(52,"Разблокировать Premium-иконки","значки icon"),(53,"Расшифровка голосовых","транскрипция voice"),(54,"Кастомные темы чатов (локально)","кастомные темы оформление обои theme")]),
        ("chats","Чаты",[(61,"Безлимитные закрепы","закрепления pin")]),
        ("network","Сеть и браузер",[(1,"Ускорить скачивание","загрузка download"),(2,"Ускорить отправку","upload загрузка"),(11,"Блокировать рекламу в браузере","adblock"),(21,"Искать и подключать прокси","MTProxy MTProto proxy"),(22,"Не подключать прокси при VPN","VPN"),(24,"Источник MTProxy","список прокси url"),(25,"Сохранённые прокси","proxy"),(31,"Показывать ID пользователя","user id профиль")]),
    ]
    rows = []
    for page, category, entries in index:
        for eid,title,words in entries:
            rows.append(f'        (.{page}, {eid}, "{title}", "{category}", "{words}")')
    s = once(s, "func ayuSettingsController(context: AccountContext) -> ViewController {", """private func ayuSearchEntries(_ query: String, snapshot: AyuRuntimeSnapshot) -> [AyuRootEntry] {
    let normalize: (String) -> String = { $0.lowercased().replacingOccurrences(of: "ё", with: "е") }
    let words = normalize(query).split(whereSeparator: { $0.isWhitespace }).map(String.init)
    if words.isEmpty { return [.search(query)] + Array(ayuRootEntries(snapshot).dropFirst()) }
    let index: [(AyuSettingsPage, Int32, String, String, String)] = [
""" + ",\n".join(rows) + """
    ]
    var result: [AyuRootEntry] = [.search(query)]
    for (offset, row) in index.enumerated() {
        let haystack = normalize(row.2 + " " + row.3 + " " + row.4)
        if words.allSatisfy({ haystack.contains($0) }) {
            result.append(.match(Int32(100 + offset), row.0, row.1, row.2, row.3))
        }
    }
    if result.count == 1 { result.append(.noMatches) }
    return result
}

func ayuSettingsController(context: AccountContext) -> ViewController {""")
    s = once(s, """    let revision = ValuePromise<Int32>(0, ignoreRepeated: false)
    var controller: ItemListController?

    let arguments = AyuRootControllerArguments(openPage: { page in""", """    let query = ValuePromise<String>("", ignoreRepeated: true)
    weak var controller: ItemListController?

    let arguments = AyuRootControllerArguments(navigate: { page, entry in""")
    s = once(s, """            controller?.push(ayuNetworkSettingsController(context: context))
        } else {
            controller?.push(ayuSettingsPageController(context: context, page: page))
        }
    })

    let signal = combineLatest(context.sharedContext.presentationData, revision.get())
    |> deliverOnMainQueue
    |> map { presentationData, _""", """            controller?.push(ayuNetworkSettingsController(context: context, searchEntryId: entry))
        } else {
            controller?.push(ayuSettingsPageController(context: context, page: page, searchEntryId: entry))
        }
    }, updateSearch: { query.set($0) })

    let signal = combineLatest(context.sharedContext.presentationData, query.get())
    |> deliverOnMainQueue
    |> map { presentationData, searchQuery""")
    s = once(s, "entries: ayuRootEntries(AyuRuntimeSettings.snapshot),", "entries: ayuSearchEntries(searchQuery, snapshot: AyuRuntimeSettings.snapshot),")
    s = once(s, """    controller = ItemListController(context: context, state: signal)
    return controller!""", """    let result = ItemListController(context: context, state: signal)
    controller = result
    return result""")
    return s

def chat(s):
    s = once(s, "        let chatTheme: Signal<ChatTheme?, NoError> = self.chatThemePromise.get()\n        |> distinctUntilChanged", """        // """ + MARK + """
        let localChatTheme: Signal<ChatTheme?, NoError>
        if let peerId = self.chatLocation.peerId {
            localChatTheme = AyuAdsSettings.localThemeSignal(account: context.account.peerId.toInt64(), peer: peerId.toInt64())
        } else {
            localChatTheme = .single(nil)
        }
        let chatTheme: Signal<ChatTheme?, NoError> = combineLatest(self.chatThemePromise.get(), localChatTheme)
        |> map { remote, local in local ?? remote }
        |> distinctUntilChanged""")
    s = once(s, "combineLatest(self.chatWallpaperPromise.get(), uploadingChatWallpaper)\n        |> map { chatWallpaper, uploadingChatWallpaper in\n            return uploadingChatWallpaper ?? chatWallpaper", "combineLatest(self.chatWallpaperPromise.get(), uploadingChatWallpaper, localChatTheme)\n        |> map { chatWallpaper, uploadingChatWallpaper, localTheme in\n            return localTheme == nil ? (uploadingChatWallpaper ?? chatWallpaper) : nil")
    return s

def selection(s):
    s = once(s, "        let peerId = self.chatLocation.peerId", "        let peerId = self.chatLocation.peerId\n        // " + MARK + "\n        let localThemes = AyuAdsSettings.localChatThemes")
    s = once(s, "                initiallySelectedTheme: chatTheme,", """                initiallySelectedTheme: (peerId.flatMap { AyuAdsSettings.localTheme(account: context.account.peerId.toInt64(), peer: $0.toInt64()) } ?? chatTheme).flatMap { $0.isEmpty ? nil : $0 },""")
    s = once(s, "                canResetWallpaper: canResetWallpaper,", "                canResetWallpaper: !localThemes && canResetWallpaper,\n                localOnly: localThemes,")
    s = once(s, "                    if canResetWallpaper && chatTheme != nil {", """                    if localThemes {
                        AyuAdsSettings.setLocalTheme(account: context.account.peerId.toInt64(), peer: peerId.toInt64(), theme: chatTheme ?? .emoticon(""))
                        self.chatThemeAndDarkAppearancePreviewPromise.set(.single((nil, nil)))
                        return
                    }
                    if canResetWallpaper && chatTheme != nil {""")
    return s

def picker(s):
    s = once(s, "    fileprivate let canResetWallpaper: Bool", "    // " + MARK + "\n    fileprivate let localOnly: Bool\n    fileprivate let canResetWallpaper: Bool")
    # Public initializer only; downstream component can consult the captured screen property.
    s = once(s, "        canResetWallpaper: Bool,\n        previewTheme: @escaping", "        canResetWallpaper: Bool,\n        localOnly: Bool = false,\n        previewTheme: @escaping")
    s = once(s, "        self.canResetWallpaper = canResetWallpaper\n        self.previewTheme", "        self.canResetWallpaper = canResetWallpaper\n        self.localOnly = localOnly\n        self.previewTheme")
    # Pass local-only mode through the two nested components.
    for old,new,count in [
        ("    let canResetWallpaper: Bool\n    let present:", "    let localOnly: Bool\n    let canResetWallpaper: Bool\n    let present:", 2),
        ("        canResetWallpaper: Bool,\n        present:", "        canResetWallpaper: Bool,\n        localOnly: Bool,\n        present:", 2),
        ("        self.canResetWallpaper = canResetWallpaper\n        self.present", "        self.canResetWallpaper = canResetWallpaper\n        self.localOnly = localOnly\n        self.present", 2),
        ("        if lhs.canResetWallpaper != rhs.canResetWallpaper {", "        if lhs.localOnly != rhs.localOnly || lhs.canResetWallpaper != rhs.canResetWallpaper {", 2),
    ]:
        if s.count(old) != count: raise RuntimeError(old)
        s = s.replace(old,new)
    s = once(s, "canResetWallpaper: component.canResetWallpaper,", "canResetWallpaper: component.canResetWallpaper,\n                        localOnly: component.localOnly,")
    s = once(s, "canResetWallpaper: self.controller?.canResetWallpaper == true,", "canResetWallpaper: self.controller?.canResetWallpaper == true,\n            localOnly: self.controller?.localOnly == true,")
    s = once(s, """        private func primaryAction() -> PrimaryAction {
            if self.selectedTheme""", """        private func primaryAction() -> PrimaryAction {
            if self.component?.localOnly == true {
                return self.selectedTheme == nil ? .resetTheme : .apply
            }
            if self.selectedTheme""")
    s = once(s, "        private func primaryButtonTitle(strings: PresentationStrings) -> String {\n            switch", """        private func primaryButtonTitle(strings: PresentationStrings) -> String {
            if self.component?.localOnly == true {
                return self.selectedTheme == nil ? "Сбросить локальную тему" : "Применить только у себя"
            }
            switch""")
    s = once(s, "            if case let .gift(gift, _) = self.selectedTheme, case let .unique(uniqueGift) = gift, let themePeerId", "            if component.localOnly {\n                proceed()\n                return\n            }\n            if case let .gift(gift, _) = self.selectedTheme, case let .unique(uniqueGift) = gift, let themePeerId")
    s = once(s, "if strongSelf.initiallySelectedTheme == nil && chatTheme == nil {", "if !strongSelf.localOnly && strongSelf.initiallySelectedTheme == nil && chatTheme == nil {")
    return s

def apply(root):
    for relative, transform in (
        (PEER + "AyuSettingsController.swift", settings),
        ("submodules/TelegramUI/Sources/ChatController.swift", chat),
        ("submodules/TelegramUI/Sources/Chat/ChatControllerThemeManagement.swift", selection),
        ("submodules/TelegramUI/Components/ChatThemeScreen/Sources/ChatThemeScreen.swift", picker),
    ):
        path = root / relative
        s = path.read_text()
        if MARK in s: continue
        path.write_text(transform(s))

if __name__ == "__main__":
    apply(Path(sys.argv[1]))
