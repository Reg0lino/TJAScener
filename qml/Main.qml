import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "pages"
import "components"

ApplicationWindow {
    id: window
    visible: true
    title: "TJAScener Studio"
    width: Math.min(Screen.width * 0.94, Math.max(Math.min(1040, Screen.width * 0.90), studio.loadInt("window/width", Math.min(1540, Screen.width * 0.94))))
    height: Math.min(Screen.height * 0.92, Math.max(Math.min(680, Screen.height * 0.88), studio.loadInt("window/height", Math.min(960, Screen.height * 0.92))))
    minimumWidth: Math.min(1040, Screen.width * 0.90)
    minimumHeight: Math.min(680, Screen.height * 0.88)
    color: "#000000"

    readonly property int scalePercent: studio.uiScale
    readonly property real s: scalePercent / 100.0
    property string themeName: studio.loadString("ui/theme", "Taiko Signal")
    readonly property var themeOptions: ["Taiko Signal", "Acid Brutalist", "Terminal Green", "Industrial Amber", "Ultraviolet", "Monochrome"]
    readonly property color accentPrimary: themeName === "Taiko Signal" ? "#EF451A"
        : themeName === "Terminal Green" ? "#8CFF60"
        : themeName === "Industrial Amber" ? "#FFB000"
        : themeName === "Ultraviolet" ? "#C77DFF"
        : themeName === "Monochrome" ? "#E6E6E6" : "#FCE92B"
    readonly property color accentSecondary: themeName === "Terminal Green" ? "#40A7FF"
        : themeName === "Industrial Amber" ? "#EF451A"
        : themeName === "Ultraviolet" ? "#40A7FF"
        : themeName === "Monochrome" ? "#858585" : "#40A7FF"
    property var hiddenSceneCodes: studio.loadStringList("scenes/hiddenCodes")
    property bool showHiddenScenes: studio.loadString("scenes/showHidden", "false") === "true"
    property var sceneCatalogRows: []
    property string activePage: {
        const savedPage = studio.loadString("ui/activePage", "Studio")
        if (savedPage === "Video Chopper") return "Video Chop"
        if (savedPage === "Library" || savedPage === "Scenes") return "Studio"
        return savedPage
    }
    property string currentAssetTab: studio.loadString("ui/assetTab", "Visualizers")
    property string songSearchText: studio.loadString("filters/songSearch", "")
    property string genreFilter: studio.loadString("filters/genre", "All genres")
    property string songStatusFilter: {
        const saved = studio.loadString("filters/songStatus", "All status")
        return ["All status", "Unassigned", "Scene", "Video"].indexOf(saved) >= 0 ? saved : "All status"
    }
    property string songSort: studio.loadString("filters/songSort", "Song title")
    property var recentTags: []
    property string assetSearchText: studio.loadString("filters/assetSearch", "")
    property string collectionFilter: studio.loadString("filters/collection", "All collections")
    property string assetSort: studio.loadString("filters/assetSort", "Library Order")
    property string activeSongId: studio.loadString("session/activeSong", "song_bela")
    property string activeBackgroundMode: studio.loadString("session/backgroundMode", "Visualizer")
    property var selectedSongIds: []
    property var selectedVisualizerIds: []
    property var selectedChopIds: []
    property var selectedReelIds: []
    property var selectedMusicVideoIds: []
    property var selectedSceneIds: []
    property var favoritesData: ({ songs: [], assets: [] })
    // App Favorites and YataiDON Game Favorites are independent filters.
    property bool songsFavoritesOnly: studio.loadString("filters/songsFavoritesOnly", "false") === "true"
    property bool gameFavoritesOnly: studio.loadString("filters/gameFavoritesOnly", "false") === "true"
    property var gameFavoriteSongIds: []
    property string activePlaylistName: ""
    property string activePlaylistFolder: ""
    property var activePlaylistSongIds: []
    property var activePlaylistReport: ({})
    property string songSortBeforePlaylist: "Song title"
    property var gameFavoritesReport: ({ fileExists: false, error: "Favorites list has not been checked yet.", matchedSongIds: [] })
    property string songBrowserMode: studio.loadString("ui/songBrowserMode", "List")
    property bool assetsFavoritesOnly: studio.loadString("filters/assetsFavoritesOnly", "false") === "true"
    property var pendingSongRows: []
    property int pendingSongOffset: 0
    property var pendingSongScrollAnchor: null
    property int songAppendBatchSize: 160
    property var assignmentDrafts: ({})
    property alias filteredSongs: songResultsModel
    property alias filteredAssets: assetResultsModel
    property string noticeTitle: ""
    property string noticeBody: ""
    property var genreOptions: ["All genres"]
    property var collectionOptions: ["All collections", "Scene Presets"]
    // Keep song records as plain JS objects and cache sort/search keys. Repeated
    // sorting/filtering should not repeatedly call ListModel.get() or normalize
    // the same strings thousands of times on slower PCs.
    property var songCatalogRows: []
    property var songSortedRowsCache: ({})
    property var metadataTargetIds: []
    property string metadataName: ""
    property string metadataTags: ""
    property bool metadataRenameFiles: false
    property var metadataRenamePreview: ({})
    property string metadataTagMode: "Add tags"
    property var songTagTargetIds: []
    property string songTagsCsv: ""
    property string songTagMode: "Add tags"
    property string songMetadataTargetId: ""
    property string songMetadataTitle: ""
    property string songMetadataArtist: ""
    property string songMetadataGenre: ""
    property string assignmentRemovalHeader: ""
    property var assignmentRemovalSongIds: []
    property string exportSourceMode: studio.loadString("export/sourceMode", "Visualizer reel")
    property string exportSequenceMode: studio.loadString("export/sequenceMode", "Semi-randomized variety")
    property string exportVisualizerOutputMode: studio.loadString("export/visualizerOutputMode", "One shared reel for all selected songs")
    property string exportDistributionMode: studio.loadString("export/distributionMode", "Semi-randomized balanced distribution")
    property bool exportUseAudioDuration: studio.loadString("export/useAudioDuration", studio.loadString("export/useWaveDuration", "true")) === "true"
    property string exportFallbackDuration: studio.loadString("export/fallbackDuration", "03:30")
    property bool exportTrimToSongDuration: studio.loadString("export/trimToSongDuration", studio.loadString("export/trimMusicVideo", "true")) === "true"
    property bool exportLoopShortVideos: studio.loadString("export/loopShortVideos", "true") === "true"
    property bool exportFadeInFromBlack: studio.loadString("export/fadeInFromBlack", "false") === "true"
    property int exportFadeDurationMs: Math.max(50, Math.min(5000, Number(studio.loadString("export/fadeDurationMs", "350")) || 350))
    property bool exportReplaceExisting: studio.loadString("export/replaceExisting", "false") === "true"
    property string preparedExportToken: ""
    property string exportReviewText: ""
    property int exportReviewChangedCount: 0
    property var pendingExportPlan: ({})
    property bool exportCancelRequested: false
    property bool exportCanCancel: false
    property string exportProgressText: "Preparing background assignments…"
    property int exportProgressCurrent: 0
    property int exportProgressTotal: 0

    function p(value) { return Math.round(value * s) }

    function setScale(value) {
        studio.uiScale = Math.max(80, Math.min(180, Math.round(value / 5) * 5))
    }

    function navigate(pageName) {
        activePage = pageName
        studio.saveString("ui/activePage", pageName)
        studio.setStatus("Workspace: " + pageName)
    }

    function setAssetTab(tabName) {
        currentAssetTab = tabName
        studio.saveString("ui/assetTab", tabName)
        // A collection selected for videos must never hide the scene gallery.
        if (tabName === "Scenes" || collectionFilter === "Scene Presets" || collectionOptions.indexOf(collectionFilter) < 0) {
            collectionFilter = "All collections"
            studio.saveString("filters/collection", collectionFilter)
        }
        refreshAssetResults()
    }

    function normalizeSongSearch(value) {
        let text = String(value || "").toLowerCase()
        try { text = text.normalize("NFKD") } catch (error) {}
        // Preserve Japanese kana/kanji as well as Latin romaji. Diacritics are
        // stripped so users can search either spelling without exact accents.
        return text.replace(/[\u0300-\u036f]/g, "")
            .replace(/[^a-z0-9\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]+/g, " ")
            .trim()
    }

    // Bounded Levenshtein keeps fuzzy search responsive across a 4K+ catalog.
    // We only care whether a token is within a small typo distance.
    function boundedEditDistance(left, right, maxDistance) {
        const a = String(left || "")
        const b = String(right || "")
        if (a === b) return 0
        if (Math.abs(a.length - b.length) > maxDistance) return maxDistance + 1
        let previous = []
        for (let j = 0; j <= b.length; ++j)
            previous[j] = j <= maxDistance ? j : maxDistance + 1
        for (let i = 1; i <= a.length; ++i) {
            let current = []
            for (let j = 0; j <= b.length; ++j) current[j] = maxDistance + 1
            current[0] = i <= maxDistance ? i : maxDistance + 1
            const first = Math.max(1, i - maxDistance)
            const last = Math.min(b.length, i + maxDistance)
            let rowMinimum = current[0]
            for (let j = first; j <= last; ++j) {
                const cost = a.charAt(i - 1) === b.charAt(j - 1) ? 0 : 1
                current[j] = Math.min(
                    current[j - 1] + 1,
                    previous[j] + 1,
                    previous[j - 1] + cost
                )
                rowMinimum = Math.min(rowMinimum, current[j])
            }
            if (rowMinimum > maxDistance) return maxDistance + 1
            previous = current
        }
        return previous[b.length]
    }

    function fuzzyTermScore(term, fields, alreadyNormalized) {
        let best = 0
        const allowedDistance = term.length <= 4 ? 1 : term.length <= 8 ? 2 : 3
        for (let f = 0; f < fields.length; ++f) {
            const field = alreadyNormalized ? String(fields[f] || "") : normalizeSongSearch(fields[f])
            if (!field) continue
            if (field === term) best = Math.max(best, 1.22)
            else if (field.indexOf(term) === 0) best = Math.max(best, 1.12)
            else if (field.indexOf(term) >= 0) best = Math.max(best, 1.04)
            const words = field.split(" ")
            for (let w = 0; w < words.length; ++w) {
                const word = words[w]
                if (!word) continue
                if (word === term) best = Math.max(best, 1.22)
                else if (word.indexOf(term) === 0) best = Math.max(best, 1.10 - Math.min(0.12, (word.length - term.length) * 0.012))
                else if (word.indexOf(term) > 0) best = Math.max(best, 0.96)
                else if (term.length >= 3 && word.length >= 3 && Math.abs(word.length - term.length) <= allowedDistance) {
                    const distance = boundedEditDistance(term, word, allowedDistance)
                    if (distance <= allowedDistance) {
                        const similarity = 1 - distance / Math.max(term.length, word.length)
                        best = Math.max(best, similarity * 0.94)
                    }
                }
            }
        }
        return best
    }

    function fuzzySongScore(song, query) {
        const normalized = normalizeSongSearch(query)
        if (normalized.length < 3) return 0
        const terms = normalized.split(" ").filter(function(term) { return term.length > 0 })
        const primaryFields = song._normalizedPrimary || [song.title, song.artist]
        const secondaryFields = song._normalizedSecondary || [song.genre, song.collection, song.category, song.tags, song.relativePath]
        const preNormalized = !!song._normalizedPrimary
        let total = 0
        for (let i = 0; i < terms.length; ++i) {
            // Title and artist hits outrank incidental matches in genre/folder metadata.
            const primaryScore = fuzzyTermScore(terms[i], primaryFields, preNormalized)
            const secondaryScore = fuzzyTermScore(terms[i], secondaryFields, preNormalized) * 0.82
            const score = primaryScore > 0 ? Math.min(1.4, primaryScore * 1.12) : secondaryScore
            if (score < 0.52) return 0
            total += score
        }
        return total / terms.length
    }

    function compareTextKeys(leftValue, rightValue) {
        const left = String(leftValue || "")
        const right = String(rightValue || "")
        return left < right ? -1 : left > right ? 1 : 0
    }

    function compareSongs(a, b) {
        if (songSort === "Artist")
            return compareTextKeys(a._sortArtist, b._sortArtist) || compareTextKeys(a._sortTitle, b._sortTitle)
        if (songSort === "Genre")
            return compareTextKeys(a._sortGenre, b._sortGenre) || compareTextKeys(a._sortTitle, b._sortTitle)
        if (songSort === "Tags")
            return compareTextKeys(a._sortTags, b._sortTags) || compareTextKeys(a._sortTitle, b._sortTitle)
        if (songSort === "Has video")
            return (a._sortVideoRank - b._sortVideoRank) || compareTextKeys(a._sortTitle, b._sortTitle)
        if (songSort === "Last Modified") {
            // App-owned Studio activity only. Untouched songs have epoch 0 and
            // naturally fall after modified songs, alphabetically by title.
            const modifiedDelta = Number(b._sortLastModified || 0) - Number(a._sortLastModified || 0)
            return modifiedDelta || compareTextKeys(a._sortTitle, b._sortTitle)
        }
        return compareTextKeys(a._sortTitle, b._sortTitle) || compareTextKeys(a._sortArtist, b._sortArtist)
    }

    function prepareSongRows(rows) {
        const prepared = []
        for (let i = 0; i < rows.length; ++i) {
            const source = rows[i]
            const row = Object.assign({}, source)
            row._sortTitle = normalizeSongSearch(row.title)
            row._sortArtist = normalizeSongSearch(row.artist)
            row._sortGenre = normalizeSongSearch(row.genre)
            row._sortTags = normalizeSongSearch(row.tags)
            row._sortVideoRank = row.backgroundStatus === "Video" ? 0
                : row.backgroundStatus === "Scene" ? 1 : 2
            row._sortLastModified = Number(row.lastModifiedEpoch || 0)
            row._normalizedPrimary = [row._sortTitle, row._sortArtist]
            row._normalizedSecondary = [row._sortGenre, normalizeSongSearch(row.collection),
                normalizeSongSearch(row.category), row._sortTags, normalizeSongSearch(row.relativePath)]
            prepared.push(row)
        }
        return prepared
    }

    function rowsForCurrentSort() {
        if (songSort === "Playlist order" && activePlaylistName.length > 0) {
            const rowById = Object.create(null)
            for (let i = 0; i < songCatalogRows.length; ++i)
                rowById[String(songCatalogRows[i].songId)] = songCatalogRows[i]
            const ordered = []
            for (let i = 0; i < activePlaylistSongIds.length; ++i) {
                const row = rowById[String(activePlaylistSongIds[i])]
                if (row) ordered.push(row)
            }
            return ordered
        }
        if (songSortedRowsCache[songSort]) return songSortedRowsCache[songSort]
        // Song title is the catalog's incoming order. Other arrangements are
        // sorted once and cached until the next catalogue/tag refresh.
        const sorted = songCatalogRows.slice(0)
        sorted.sort(compareSongs)
        songSortedRowsCache[songSort] = sorted
        return sorted
    }

    function refreshSongResults() {
        // Capture the visible song identity and its vertical offset before
        // replacing the model. This keeps the user's place after rescans,
        // metadata edits, favorites changes and Arrange By changes.
        pendingSongScrollAnchor = songBrowserPane ? songBrowserPane.captureScrollAnchor() : null
        songAppendTimer.stop()
        pendingSongRows = []
        pendingSongOffset = 0
        songResultsModel.clear()

        const needle = songSearchText.trim()
        const useFuzzy = needle.length >= 3
        const sourceRows = rowsForCurrentSort()
        const candidates = []
        for (let i = 0; i < sourceRows.length; ++i) {
            const song = sourceRows[i]
            if (activePlaylistName.length > 0 && activePlaylistSongIds.indexOf(String(song.songId)) < 0) continue
            if (songsFavoritesOnly && !isSongFavorite(song.songId)) continue
            if (gameFavoritesOnly && gameFavoriteSongIds.indexOf(String(song.songId)) < 0) continue
            if (genreFilter !== "All genres" && song.genre !== genreFilter) continue
            if (songStatusFilter !== "All status" && song.backgroundStatus !== songStatusFilter) continue
            const score = useFuzzy ? fuzzySongScore(song, needle) : 0
            if (useFuzzy && score <= 0) continue
            candidates.push({ row: song, score: score, sourceIndex: i })
        }
        // Fuzzy results are ranked by match quality; stable ties retain the
        // selected Arrange By ordering, including Last Modified.
        if (useFuzzy) {
            candidates.sort(function(left, right) {
                return (right.score - left.score) || (left.sourceIndex - right.sourceIndex)
            })
        }
        const resultRows = []
        for (let j = 0; j < candidates.length; ++j) {
            const song = candidates[j].row
            resultRows.push({
                songId: song.songId, title: song.title, artist: song.artist,
                artistSource: song.artistSource || "", genre: song.genre, collection: song.collection,
                audioPath: song.audioPath || "", audioStatus: song.audioStatus || "No audio file found",
                audioFormat: song.audioFormat || "", tags: song.tags || "",
                backgroundStatus: song.backgroundStatus,
                sceneAssignmentLabel: song.sceneAssignmentLabel || "—",
                videoAssignmentLabel: song.videoAssignmentLabel || "—",
                assignmentDetails: song.assignmentDetails || "",
                sceneAssignments: song.sceneAssignments || (song.scenePreset ? [song.scenePreset] : []),
                videoReferences: song.videoReferences || [],
                declaredGenre: song.declaredGenre || "",
                folderPath: song.folderPath || "", relativePath: song.relativePath || "",
                sourceTitle: song.sourceTitle || song.title || "",
                sourceArtist: song.sourceArtist || song.artist || "",
                category: song.category || "",
                genreSource: song.genreSource || "",
                lastModifiedUtc: song.lastModifiedUtc || "",
                lastModifiedEpoch: Number(song.lastModifiedEpoch || 0),
                lastOperation: song.lastOperation || ""
            })
        }
        pendingSongRows = resultRows
        // The tree is a real Qt item model; TreeView virtualizes its visible rows.
        // Feed it the exact same filtered rows as List mode so all filters agree.
        studio.setSongFolderTreeRows(JSON.stringify(resultRows))
        if (pendingSongRows.length === 0) {
            Qt.callLater(function() {
                if (songBrowserPane) songBrowserPane.restoreScrollAnchor(pendingSongScrollAnchor)
            })
        } else {
            songAppendTimer.start()
        }
    }

    function appendSongResultsBatch() {
        const end = Math.min(pendingSongRows.length, pendingSongOffset + songAppendBatchSize)
        for (let i = pendingSongOffset; i < end; ++i)
            songResultsModel.append(pendingSongRows[i])
        pendingSongOffset = end
        if (pendingSongOffset >= pendingSongRows.length) {
            songAppendTimer.stop()
            const anchor = pendingSongScrollAnchor
            Qt.callLater(function() {
                if (songBrowserPane) songBrowserPane.restoreScrollAnchor(anchor)
            })
        }
    }

    function refreshAssetResults() {
        assetResultsModel.clear()
        const needle = assetSearchText.trim().toLowerCase()
        const requiredType = currentAssetTab === "Scenes" ? "Scene"
            : currentAssetTab === "Visualizers" ? "Visualizer"
            : currentAssetTab === "Generated Reels" ? "Generated Reel"
            : currentAssetTab === "Music Videos" ? "Music Video"
            : currentAssetTab === "Chops" ? "Chop" : "Music Video"
        let rows = []
        for (let i = 0; i < assetCatalog.count; ++i) {
            const asset = assetCatalog.get(i)
            if (asset.assetType !== requiredType) continue
            if (assetsFavoritesOnly && !isAssetFavorite(asset.assetId)) continue
            if (asset.assetType === "Scene" && asset.hidden === true && !showHiddenScenes) continue
            if (currentAssetTab !== "Scenes" && collectionFilter !== "All collections" && asset.collection !== collectionFilter) continue
            const searchText = (asset.title + " " + asset.collection + " " + asset.tags + " " + asset.style + " " + (asset.relativePath || "")).toLowerCase()
            if (needle.length && searchText.indexOf(needle) < 0) continue
            rows.push({
                assetId: asset.assetId, title: asset.title, assetType: asset.assetType,
                collection: asset.collection, duration: asset.duration,
                durationSeconds: asset.durationSeconds, tags: asset.tags,
                style: asset.style, thumbnail: asset.thumbnail, sourcePath: asset.sourcePath,
                sourceAssetType: asset.sourceAssetType || asset.assetType,
                size: asset.size || "", sizeBytes: asset.sizeBytes || 0,
                lastModifiedEpoch: Number(asset.lastModifiedEpoch || 0),
                resolution: asset.resolution || "",
                relativePath: asset.relativePath || asset.assetId,
                sceneCode: asset.sceneCode || "", hidden: asset.hidden === true,
                hasScreenshot: asset.hasScreenshot === true
            })
        }
        if (assetSort === "Name" || (assetsFavoritesOnly && assetSort === "Library Order"))
            rows.sort((a, b) => a.title.localeCompare(b.title, undefined, { sensitivity: "base" }))
        else if (assetSort === "Last Modified") rows.sort((a, b) => (b.lastModifiedEpoch || 0) - (a.lastModifiedEpoch || 0) || a.title.localeCompare(b.title, undefined, { sensitivity: "base" }))
        else if (assetSort === "Duration") rows.sort((a, b) => a.durationSeconds - b.durationSeconds)
        else if (assetSort === "Size") rows.sort((a, b) => (a.sizeBytes || 0) - (b.sizeBytes || 0))
        else if (assetSort === "Tags") rows.sort((a, b) => a.tags.localeCompare(b.tags))
        for (let j = 0; j < rows.length; ++j) assetResultsModel.append(rows[j])
    }

    function retainAssetIds(ids, typeName, rows) {
        let kept = []
        for (let a = 0; a < ids.length; ++a) {
            for (let b = 0; b < rows.length; ++b) {
                if (rows[b].assetId === ids[a] && rows[b].assetType === typeName) { kept.push(ids[a]); break }
            }
        }
        return kept
    }

    function toggleSongSelection(songId, checked) {
        let next = selectedSongIds.slice(0)
        const index = next.indexOf(songId)
        if (checked && index < 0) next.push(songId)
        else if (!checked && index >= 0) next.splice(index, 1)
        selectedSongIds = next
    }

    function activateSong(songId) {
        activeSongId = songId
        studio.saveString("session/activeSong", songId)
        // Deliberately do not clear song or asset selection when changing songs.
        const song = findSong(songId)
        studio.setStatus(song ? "Active song: " + song.title + " · working selections preserved" : "Song selected")
    }

    function findSong(songId) {
        for (let i = 0; i < songCatalogRows.length; ++i) {
            const song = songCatalogRows[i]
            if (song.songId === songId) return song
        }
        return null
    }

    function selectVisibleSongs() {
        let next = selectedSongIds.slice(0)
        for (let i = 0; i < filteredSongs.count; ++i) {
            const id = filteredSongs.get(i).songId
            if (next.indexOf(id) < 0) next.push(id)
        }
        selectedSongIds = next
    }

    function clearSongSelection() {
        selectedSongIds = []
    }

    function refreshFavoritesFromBridge() {
        try {
            const parsed = JSON.parse(studio.favoritesJson || "{}")
            favoritesData = {
                songs: Array.isArray(parsed.songs) ? parsed.songs : [],
                assets: Array.isArray(parsed.assets) ? parsed.assets : []
            }
        } catch (error) {
            favoritesData = ({ songs: [], assets: [] })
        }
    }

    function isSongFavorite(songId) { return favoritesData.songs.indexOf(String(songId)) >= 0 }
    function isAssetFavorite(assetId) { return favoritesData.assets.indexOf(String(assetId)) >= 0 }
    function toggleSongFavorite(songId) { studio.toggleFavorite("songs", String(songId)) }
    function toggleAssetFavorite(assetId) { studio.toggleFavorite("assets", String(assetId)) }

    function toggleSongsFavoritesOnly() {
        songsFavoritesOnly = !songsFavoritesOnly
        studio.saveString("filters/songsFavoritesOnly", songsFavoritesOnly ? "true" : "false")
        if (songsFavoritesOnly) {
            songSort = "Song title"
            studio.saveString("filters/songSort", songSort)
        }
        songSortedRowsCache = ({})
        refreshSongResults()
    }

    function toggleGameFavoritesOnly() {
        gameFavoritesOnly = !gameFavoritesOnly
        studio.saveString("filters/gameFavoritesOnly", gameFavoritesOnly ? "true" : "false")
        if (gameFavoritesOnly) {
            // The bridge emits Game Favorites after rebuilding the match report;
            // its signal handler refreshes the results with the new song IDs.
            studio.refreshGameFavorites()
        } else {
            refreshSongResults()
        }
    }

    function openSongPlaylist() {
        const payload = studio.choosePlaylistDirectory()
        if (!payload) return

        let report = null
        try {
            report = JSON.parse(payload)
        } catch (error) {
            showNotice("Playlist could not be opened", "The playlist match report could not be read.")
            return
        }
        if (!report || report.ok !== true) {
            showNotice("Playlist could not be opened", report && report.error ? report.error : "The selected folder is not a valid playlist.")
            return
        }

        if (!activePlaylistName || songSort !== "Playlist order")
            songSortBeforePlaylist = songSort

        activePlaylistName = String(report.playlistName || "Playlist")
        activePlaylistFolder = String(report.folderPath || "")
        activePlaylistSongIds = Array.isArray(report.matchedSongIds)
            ? report.matchedSongIds.map(function(id) { return String(id) }) : []
        activePlaylistReport = report
        songSort = "Playlist order"

        // A newly opened playlist starts at its first entry. Search remains a
        // secondary filter within the active playlist after this point.
        songBrowserPane.clearSearch()
        refreshSongResults()
        studio.setStatus("Playlist loaded · " + activePlaylistSongIds.length.toLocaleString()
            + " matched song(s) · " + Number(report.unmatchedCount || 0) + " unmatched · "
            + Number(report.ambiguousCount || 0) + " ambiguous")
    }

    function clearSongPlaylist() {
        if (!activePlaylistName) return
        activePlaylistName = ""
        activePlaylistFolder = ""
        activePlaylistSongIds = []
        activePlaylistReport = ({})
        if (songSort === "Playlist order") {
            songSort = songSortBeforePlaylist || "Song title"
            studio.saveString("filters/songSort", songSort)
        }
        refreshSongResults()
        studio.setStatus("Playlist filter cleared · showing the full song catalog")
    }

    function setSongBrowserMode(mode) {
        if (mode !== "List" && mode !== "Folder Tree") return
        songBrowserMode = mode
        studio.saveString("ui/songBrowserMode", mode)
    }

    function refreshGameFavoritesFromBridge(reportJson) {
        try {
            const report = JSON.parse(reportJson || "{}")
            gameFavoritesReport = report
            gameFavoriteSongIds = Array.isArray(report.matchedSongIds)
                ? report.matchedSongIds.map(function(id) { return String(id) }) : []
        } catch (error) {
            gameFavoritesReport = ({ fileExists: false, error: "Could not read Game Favorites report.", matchedSongIds: [] })
            gameFavoriteSongIds = []
        }
        refreshSongResults()
    }

    function toggleAssetsFavoritesOnly() {
        assetsFavoritesOnly = !assetsFavoritesOnly
        studio.saveString("filters/assetsFavoritesOnly", assetsFavoritesOnly ? "true" : "false")
        refreshAssetResults()
    }

    function currentAssetType() {
        return currentAssetTab === "Scenes" ? "Scene"
            : currentAssetTab === "Visualizers" ? "Visualizer"
            : currentAssetTab === "Generated Reels" ? "Generated Reel"
            : currentAssetTab === "Music Videos" ? "Music Video"
            : currentAssetTab === "Chops" ? "Chop" : "Music Video"
    }

    function selectedIdsForType(assetType) {
        if (assetType === "Scene") return selectedSceneIds
        if (assetType === "Visualizer") return selectedVisualizerIds
        if (assetType === "Generated Reel") return selectedReelIds
        if (assetType === "Chop") return selectedChopIds
        return selectedMusicVideoIds
    }

    function saveSelectedIdsForType(assetType, ids) {
        // Selection is intentionally session-only. It survives song/tab changes
        // during a working batch, but is not restored across application restarts.
        if (assetType === "Scene") selectedSceneIds = ids
        else if (assetType === "Visualizer") selectedVisualizerIds = ids
        else if (assetType === "Generated Reel") selectedReelIds = ids
        else if (assetType === "Chop") selectedChopIds = ids
        else selectedMusicVideoIds = ids
    }

    function isAssetSelected(assetId, assetType) {
        return selectedIdsForType(assetType).indexOf(assetId) >= 0
    }

    function toggleAssetSelection(assetId, assetType, checked) {
        let next = selectedIdsForType(assetType).slice(0)
        const index = next.indexOf(assetId)
        if (checked && index < 0) next.push(assetId)
        else if (!checked && index >= 0) next.splice(index, 1)
        saveSelectedIdsForType(assetType, next)
        activeBackgroundMode = assetType
        studio.saveString("session/backgroundMode", activeBackgroundMode)
        studio.setStatus(assetType + " selection updated · selections persist when changing songs and tabs")
    }

    function selectVisibleAssets() {
        const assetType = currentAssetType()
        let next = selectedIdsForType(assetType).slice(0)
        for (let i = 0; i < filteredAssets.count; ++i) {
            const id = filteredAssets.get(i).assetId
            if (next.indexOf(id) < 0) next.push(id)
        }
        saveSelectedIdsForType(assetType, next)
        activeBackgroundMode = assetType
        studio.saveString("session/backgroundMode", activeBackgroundMode)
    }

    function clearCurrentAssetSelection() {
        saveSelectedIdsForType(currentAssetType(), [])
    }

    function clearAllAssetSelections() {
        selectedVisualizerIds = []
        selectedChopIds = []
        selectedReelIds = []
        selectedMusicVideoIds = []
        selectedSceneIds = []
        studio.setStatus("Cleared all persistent background asset selections")
    }

    function selectedAssetEntries() {
        const groups = [
            { type: "Scene", ids: selectedSceneIds },
            { type: "Visualizer", ids: selectedVisualizerIds },
            { type: "Chop", ids: selectedChopIds },
            { type: "Generated Reel", ids: selectedReelIds },
            { type: "Music Video", ids: selectedMusicVideoIds }
        ]
        const entries = []
        for (let groupIndex = 0; groupIndex < groups.length; ++groupIndex) {
            const group = groups[groupIndex]
            for (let i = 0; i < group.ids.length; ++i) {
                const asset = findAsset(group.ids[i])
                entries.push({
                    assetId: group.ids[i],
                    assetType: group.type,
                    title: String(asset && asset.title ? asset.title : group.ids[i])
                })
            }
        }
        return entries
    }

    function selectedAssetNames() {
        return selectedAssetEntries().map(function(entry) { return entry.title })
    }

    function totalSelectedAssetCount() {
        return selectedSceneIds.length + selectedVisualizerIds.length + selectedChopIds.length
            + selectedReelIds.length + selectedMusicVideoIds.length
    }

    function removePersistentAssetSelection(assetId, assetType) {
        const next = selectedIdsForType(assetType).slice(0)
        const index = next.indexOf(assetId)
        if (index < 0) return
        next.splice(index, 1)
        saveSelectedIdsForType(assetType, next)
        studio.setStatus("Removed " + assetType + " from the persistent selection")
    }

    function findAsset(assetId) {
        for (let i = 0; i < assetCatalog.count; ++i) {
            const asset = assetCatalog.get(i)
            if (asset.assetId === assetId) return asset
        }
        return null
    }

    function openAssetMetadataEditor() {
        const ids = selectedIdsForType(currentAssetType())
        if (ids.length === 0) {
            showNotice("Nothing selected", "Select one or more video assets before editing their metadata.")
            return
        }
        metadataTargetIds = ids.slice(0)
        const first = ids.length === 1 ? findAsset(ids[0]) : null
        metadataName = first ? first.title : ""
        metadataTags = first ? first.tags : ""
        metadataTagMode = "Add tags"
        metadataRenameFiles = false
        metadataRenamePreview = ({})
        metadataDialog.open()
    }

    function saveAssetMetadata() {
        if (metadataTargetIds.length === 0) return
        if (metadataRenameFiles) {
            const raw = studio.previewVideoAssetRename(metadataTargetIds, metadataName)
            let preview = {}
            try { preview = JSON.parse(raw) } catch (error) { preview = { ok: false, error: String(error) } }
            if (!preview.ok) {
                showNotice("Rename preview failed", preview.error || "The selected files could not be renamed.")
                return
            }
            metadataRenamePreview = preview
            metadataDialog.close()
            assetRenameReviewDialog.open()
            return
        }
        studio.saveAssetMetadata(metadataTargetIds, metadataName, metadataTags, metadataTagMode)
        metadataDialog.close()
    }

    function confirmVideoAssetRename() {
        const raw = studio.applyVideoAssetRename(
            String(metadataRenamePreview.token || ""), metadataTags, metadataTagMode
        )
        let result = {}
        try { result = JSON.parse(raw) } catch (error) { result = { ok: false, error: String(error) } }
        if (!result.ok) {
            assetRenameReviewDialog.close()
            showNotice("Rename failed", result.error || "The files could not be renamed.")
            return
        }
        if (result.started === true) {
            assetRenameReviewDialog.close()
            return
        }
    }

    function openSongTagEditor() {
        if (selectedSongIds.length === 0) {
            showNotice("No songs selected", "Select one or more songs before editing song tags.")
            return
        }
        songTagTargetIds = selectedSongIds.slice(0)
        const first = songTagTargetIds.length === 1 ? findSong(songTagTargetIds[0]) : null
        songTagsCsv = first ? (first.tags || "") : ""
        songTagMode = "Add tags"
        songTagDialog.open()
    }

    function saveSongTags() {
        if (songTagTargetIds.length === 0) return
        studio.saveSongTags(songTagTargetIds, songTagsCsv, songTagMode)
        songTagDialog.close()
    }

    function openSongMetadataEditor() {
        if (selectedSongIds.length !== 1) {
            showNotice("Select one song", "Edit Metadata is available only when exactly one song is selected.")
            return
        }
        const song = findSong(selectedSongIds[0])
        if (!song) {
            showNotice("Song not found", "Rescan the song catalog before editing metadata.")
            return
        }
        songMetadataTargetId = song.songId
        songMetadataTitle = song.title || ""
        songMetadataArtist = song.artist || ""
        songMetadataGenre = song.metadataOverride === true ? (song.genre || "") : (song.declaredGenre !== undefined ? (song.declaredGenre || "") : (song.sourceGenre || ""))
        songMetadataDialog.open()
    }

    function saveSongMetadata() {
        if (!songMetadataTargetId) return
        studio.saveSongMetadata(songMetadataTargetId, songMetadataTitle, songMetadataArtist, songMetadataGenre)
        songMetadataDialog.close()
    }

    function hasSongAssignment(songId, headerName) {
        const song = findSong(String(songId || ""))
        if (!song) return false
        if (headerName === "SCENEPRESET") {
            const scenes = song.sceneAssignments || (song.scenePreset ? [song.scenePreset] : [])
            return scenes.length > 0
        }
        if (headerName === "BGMOVIE")
            return (song.videoReferences || []).length > 0
        return false
    }

    function requestClearSongAssignment(songId, headerName) {
        const cleanSongId = String(songId || "").trim()
        const key = String(headerName || "").trim().toUpperCase()
        if (!cleanSongId || ["SCENEPRESET", "BGMOVIE"].indexOf(key) < 0) return
        const song = findSong(cleanSongId)
        if (!song) {
            showNotice("Song not found", "Rescan the song catalog before clearing an assignment.")
            return
        }
        if (!hasSongAssignment(cleanSongId, key)) return
        assignmentRemovalHeader = key
        // The bridge accepts a list for its worker API, but the UI deliberately
        // sends exactly one song ID. Clearing never follows the batch selection.
        assignmentRemovalSongIds = [cleanSongId]
        clearSongAssignmentDialog.open()
    }

    function confirmClearSongAssignment() {
        if (assignmentRemovalSongIds.length !== 1 || !assignmentRemovalHeader) return
        studio.clearSongAssignments([assignmentRemovalSongIds[0]], assignmentRemovalHeader)
        clearSongAssignmentDialog.close()
    }

    function addTagToSearch(currentText, tag) {
        const clean = String(tag || "").trim()
        if (!clean) return String(currentText || "")
        const current = String(currentText || "").trim()
        const terms = current.split(/\s+/)
        if (terms.some(function(term) { return term.toLowerCase() === clean.toLowerCase() })) return current
        return current ? current + " " + clean : clean
    }

    function exportModeForTab(tabName) {
        if (tabName === "Scenes") return "Scene preset"
        if (tabName === "Generated Reels") return "Existing generated reel"
        if (tabName === "Music Videos") return "Full music video"
        if (tabName === "Chops") return "Chopped clip"
        return "Visualizer reel"
    }

    function exportAssetIds(mode) {
        if (mode === "Visualizer reel") return selectedVisualizerIds
        if (mode === "Existing generated reel") return selectedReelIds
        if (mode === "Chopped clip") return selectedChopIds
        if (mode === "Full music video") return selectedMusicVideoIds
        return selectedSceneIds
    }

    function exportAssetType(mode) {
        if (mode === "Visualizer reel") return "Visualizer"
        if (mode === "Existing generated reel") return "Generated Reel"
        if (mode === "Chopped clip") return "Chop"
        if (mode === "Full music video") return "Music Video"
        return "Scene"
    }

    function assetFrameRate(assetId) {
        const asset = findAsset(assetId)
        if (!asset) return 0
        const raw = String(asset.fps || "").trim()
        if (!raw) return 0
        let rate = 0
        if (raw.indexOf("/") >= 0) {
            const parts = raw.split("/")
            if (parts.length === 2) rate = Number(parts[0]) / Number(parts[1])
        } else {
            rate = Number(raw)
        }
        return Number.isFinite(rate) && rate >= 1 && rate <= 240 ? rate : 0
    }

    function frameStepForAssets(ids) {
        let slowestRate = Infinity
        for (let i = 0; i < ids.length; ++i) {
            const rate = assetFrameRate(ids[i])
            if (rate > 0) slowestRate = Math.min(slowestRate, rate)
        }
        const fps = Number.isFinite(slowestRate) ? slowestRate : 30.0
        return { fps: fps, stepSeconds: 1.0 / fps, sourceCount: ids.length }
    }

    function frameStepsForExportModes() {
        return {
            "Visualizer reel": frameStepForAssets(selectedVisualizerIds),
            "Existing generated reel": frameStepForAssets(selectedReelIds),
            "Chopped clip": frameStepForAssets(selectedChopIds),
            "Full music video": frameStepForAssets(selectedMusicVideoIds)
        }
    }

    function openExportDialog() {
        if (selectedSongIds.length === 0) {
            showNotice("Select songs first", "Choose one or more songs in the left pane before assigning backgrounds.")
            return
        }
        const counts = {
            "Visualizer reel": selectedVisualizerIds.length,
            "Existing generated reel": selectedReelIds.length,
            "Chopped clip": selectedChopIds.length,
            "Full music video": selectedMusicVideoIds.length,
            "Scene preset": selectedSceneIds.length
        }
        if (counts["Visualizer reel"] + counts["Existing generated reel"] + counts["Chopped clip"] + counts["Full music video"] + counts["Scene preset"] === 0) {
            showNotice("Select a background", "Choose visualizer clips, chopped clips, an existing reel, a full music video, or a scene preset first.")
            return
        }
        let preferred = exportModeForTab(currentAssetTab)
        if (!counts[preferred]) {
            if (counts[exportSourceMode]) preferred = exportSourceMode
            else if (counts["Visualizer reel"]) preferred = "Visualizer reel"
            else if (counts["Existing generated reel"]) preferred = "Existing generated reel"
            else if (counts["Chopped clip"]) preferred = "Chopped clip"
            else if (counts["Full music video"]) preferred = "Full music video"
            else preferred = "Scene preset"
        }
        exportDialog.songCount = selectedSongIds.length
        exportDialog.visualizerCount = counts["Visualizer reel"]
        exportDialog.reelCount = counts["Existing generated reel"]
        exportDialog.chopCount = counts["Chopped clip"]
        exportDialog.musicVideoCount = counts["Full music video"]
        exportDialog.sceneCount = counts["Scene preset"]
        exportDialog.initialSourceMode = preferred
        exportDialog.initialSequenceMode = exportSequenceMode
        exportDialog.initialVisualizerOutputMode = exportVisualizerOutputMode
        exportDialog.initialDistributionMode = exportDistributionMode
        exportDialog.initialUseAudioDuration = exportUseAudioDuration
        exportDialog.initialFallbackDuration = exportFallbackDuration
        exportDialog.initialTrimToSongDuration = exportTrimToSongDuration
        exportDialog.initialLoopShortVideos = exportLoopShortVideos
        exportDialog.initialVideoOffsetSteps = frameStepsForExportModes()
        exportDialog.initialFadeInFromBlack = exportFadeInFromBlack
        exportDialog.initialFadeInDurationMs = exportFadeDurationMs
        exportDialog.initialReplaceExisting = exportReplaceExisting
        exportDialog.open()
    }

    function acceptExportConfiguration(sourceMode, sequenceMode, visualizerOutputMode, distributionMode, useAudioDuration, fallbackDuration, trimToSongDuration, loopShortVideos, videoOffsetSeconds, fadeInFromBlack, fadeInDurationMs, replaceExisting) {
        const ids = exportAssetIds(sourceMode).slice(0)
        if (selectedSongIds.length === 0) {
            showNotice("Select songs first", "Choose one or more songs before reviewing the export batch.")
            return false
        }
        if (ids.length === 0) {
            showNotice("No source assets selected", "Select at least one source asset before reviewing the export batch.")
            return false
        }

        // Persist configuration preferences, but do not create or overwrite song
        // assignment drafts until the user approves the checklist on the next step.
        exportSourceMode = sourceMode
        exportSequenceMode = sequenceMode
        exportVisualizerOutputMode = visualizerOutputMode
        exportDistributionMode = distributionMode
        exportUseAudioDuration = useAudioDuration
        exportFallbackDuration = fallbackDuration
        exportTrimToSongDuration = trimToSongDuration
        exportLoopShortVideos = loopShortVideos
        exportFadeInFromBlack = fadeInFromBlack
        exportFadeDurationMs = fadeInDurationMs
        exportReplaceExisting = replaceExisting
        studio.saveString("export/sourceMode", sourceMode)
        studio.saveString("export/sequenceMode", sequenceMode)
        studio.saveString("export/visualizerOutputMode", visualizerOutputMode)
        studio.saveString("export/distributionMode", distributionMode)
        studio.saveString("export/useAudioDuration", useAudioDuration ? "true" : "false")
        studio.saveString("export/fallbackDuration", fallbackDuration)
        studio.saveString("export/trimToSongDuration", trimToSongDuration ? "true" : "false")
        studio.saveString("export/loopShortVideos", loopShortVideos ? "true" : "false")
        studio.saveString("export/fadeInFromBlack", fadeInFromBlack ? "true" : "false")
        studio.saveString("export/fadeDurationMs", String(fadeInDurationMs))
        studio.saveString("export/trimMusicVideo", trimToSongDuration ? "true" : "false")
        studio.saveString("export/replaceExisting", replaceExisting ? "true" : "false")

        pendingExportPlan = {
            mode: sourceMode,
            assetType: exportAssetType(sourceMode),
            assetIds: ids,
            sequenceMode: sequenceMode,
            visualizerOutputMode: visualizerOutputMode,
            distributionMode: distributionMode,
            useAudioDuration: useAudioDuration,
            fallbackDuration: fallbackDuration,
            videoOffsetSeconds: videoOffsetSeconds,
            fadeInFromBlack: fadeInFromBlack,
            fadeInDurationMs: fadeInDurationMs,
            trimToSongDuration: trimToSongDuration,
            loopShortVideos: loopShortVideos,
            trimMusicVideo: trimToSongDuration,
            loopShortReels: loopShortVideos,
            replaceExisting: replaceExisting,
            updatedAt: new Date().toISOString()
        }

        exportReviewSongRows.clear()
        for (let i = 0; i < selectedSongIds.length; ++i) {
            const songId = selectedSongIds[i]
            const song = findSong(songId)
            exportReviewSongRows.append({
                songId: songId,
                title: String(song && song.title ? song.title : songId),
                artist: String(song && song.artist ? song.artist : "Artist unknown"),
                folderPath: String(song && song.folderPath ? song.folderPath : ""),
                include: true
            })
        }

        exportReviewAssetRows.clear()
        for (let j = 0; j < ids.length; ++j) {
            const assetId = ids[j]
            const asset = findAsset(assetId)
            exportReviewAssetRows.append({
                assetId: assetId,
                title: String(asset && asset.title ? asset.title : assetId),
                assetType: String(asset && asset.assetType ? asset.assetType : exportAssetType(sourceMode)),
                collection: String(asset && asset.collection ? asset.collection : ""),
                duration: String(asset && asset.duration ? asset.duration : ""),
                include: true
            })
        }

        studio.setStatus("Assignment settings staged · review the exact songs and source assets before rendering")
        return true
    }

    function exportReviewCount(model) {
        let total = 0
        for (let i = 0; i < model.count; ++i) if (model.get(i).include) total++
        return total
    }

    function setExportReviewAll(model, include) {
        for (let i = 0; i < model.count; ++i) model.setProperty(i, "include", include)
    }

    function buildReviewedExport() {
        const approvedSongIds = []
        const approvedAssetIds = []
        for (let i = 0; i < exportReviewSongRows.count; ++i) {
            const row = exportReviewSongRows.get(i)
            if (row.include) approvedSongIds.push(row.songId)
        }
        for (let j = 0; j < exportReviewAssetRows.count; ++j) {
            const row = exportReviewAssetRows.get(j)
            if (row.include) approvedAssetIds.push(row.assetId)
        }

        if (approvedSongIds.length === 0) {
            showNotice("No songs included", "Check at least one song before building backgrounds.")
            return
        }
        if (approvedAssetIds.length === 0) {
            showNotice("No background sources included", "Check at least one source asset before building backgrounds.")
            return
        }
        if (!pendingExportPlan || !pendingExportPlan.mode) {
            showNotice("Export settings expired", "Reopen the assignment options and review the batch again.")
            return
        }

        // The checklist becomes the new active working selection. Accidental
        // selections are removed from the current session before any rendering.
        selectedSongIds = approvedSongIds
        saveSelectedIdsForType(pendingExportPlan.assetType, approvedAssetIds)
        activeBackgroundMode = pendingExportPlan.assetType
        studio.saveString("session/backgroundMode", activeBackgroundMode)

        const approvedPlan = Object.assign({}, pendingExportPlan, { assetIds: approvedAssetIds })
        const nextDrafts = Object.assign({}, assignmentDrafts)
        for (let k = 0; k < approvedSongIds.length; ++k)
            nextDrafts[approvedSongIds[k]] = Object.assign({}, approvedPlan)
        assignmentDrafts = nextDrafts
        studio.saveString("session/assignmentDrafts", JSON.stringify(assignmentDrafts))
        studio.recordSongActivity(approvedSongIds, "Background assignment configured")

        pendingExportPlan = ({})
        exportSelectionReviewDialog.close()
        studio.setStatus("Batch confirmed · building backgrounds for " + approvedSongIds.length + " song(s)")
        Qt.callLater(function() { window.reviewApplyNotice() })
    }

    function reviewApplyNotice() {
        if (selectedSongIds.length === 0) {
            showNotice("Select songs first", "Choose one or more songs before building background assignments.")
            return
        }

        const groupsByPlan = ({})
        const missingSongs = []
        for (let i = 0; i < selectedSongIds.length; ++i) {
            const songId = selectedSongIds[i]
            const plan = assignmentDrafts[songId]
            if (!plan) {
                const row = findSong(songId)
                missingSongs.push(row ? row.title : songId)
                continue
            }
            const key = JSON.stringify(plan)
            if (!groupsByPlan[key]) groupsByPlan[key] = { songIds: [], plan: plan }
            groupsByPlan[key].songIds.push(songId)
        }

        if (missingSongs.length > 0) {
            showNotice("Some songs have no background assignment plan",
                missingSongs.slice(0, 20).join("\n") +
                (missingSongs.length > 20 ? "\n…and " + (missingSongs.length - 20) + " more." : "") +
                "\n\nSelect those songs and use ASSIGN BG VIDEO / SCENE to configure and build the assignment.")
            return
        }

        const groups = Object.keys(groupsByPlan).map(function(key) { return groupsByPlan[key] })
        if (groups.length === 0) {
            showNotice("No background assignment plans found", "Choose a background source and build the assignment first.")
            return
        }

        exportProgressText = "Building the selected backgrounds. You can cancel the active render or stop the remaining batch."
        exportProgressCurrent = 0
        exportProgressTotal = 0
        preparedExportToken = ""
        exportCancelRequested = false
        exportCanCancel = true
        exportProgressDialog.open()
        studio.prepareExport(JSON.stringify({ groups: groups }))
    }

    function applyReviewedExport() {
        if (!preparedExportToken) return
        exportProgressText = "Writing the approved TJA assignments and creating protected backups…"
        exportProgressCurrent = 0
        exportProgressTotal = exportReviewChangedCount
        exportCanCancel = false
        exportReviewDialog.close()
        exportProgressDialog.open()
        studio.applyPreparedExport(preparedExportToken)
    }

    function showNotice(title, body) {
        noticeTitle = title
        noticeBody = body
        noticeDialog.open()
    }

    function currentSongDraftCount() {
        let total = 0
        for (let i = 0; i < selectedSongIds.length; ++i) if (assignmentDrafts[selectedSongIds[i]]) total++
        return total
    }

    // Dynamic ListModels must start empty. Scene placeholders are inserted by
    // seedScenePlaceholders() so the model can safely accept real video rows later.
    ListModel { id: songResultsModel; dynamicRoles: true }
    ListModel { id: assetCatalog; dynamicRoles: true }
    ListModel { id: assetResultsModel; dynamicRoles: true }
    ListModel { id: exportReviewSongRows; dynamicRoles: true }
    ListModel { id: exportReviewAssetRows; dynamicRoles: true }

    Timer {
        id: songAppendTimer
        interval: 1
        repeat: true
        onTriggered: window.appendSongResultsBatch()
    }

    function parseRowsPayload(payload, label) {
        try {
            const rows = JSON.parse(payload)
            if (!Array.isArray(rows)) throw new Error("Expected a JSON array")
            return rows
        } catch (error) {
            studio.setStatus(label + " data could not be read: " + error)
            showNotice("Library data error", label + " data could not be decoded. See the status message for details.")
            return null
        }
    }

    function seedScenePlaceholders() {
        if (sceneCatalogRows.length > 0) return
        try {
            const scenes = JSON.parse(studio.scenePresetsJson)
            if (!Array.isArray(scenes)) throw new Error("Scene preset catalogue was not an array")
            sceneCatalogRows = []
            for (let i = 0; i < scenes.length; ++i) {
                const row = Object.assign({}, scenes[i])
                row.hidden = hiddenSceneCodes.indexOf(row.sceneCode) >= 0
                sceneCatalogRows.push(row)
                assetCatalog.append(row)
            }
            studio.setStatus("Loaded " + sceneCatalogRows.length + " scene presets")
        } catch (error) {
            studio.setStatus("Scene preset catalogue could not be loaded: " + error)
        }
    }

    function toggleShowHiddenScenes() {
        showHiddenScenes = !showHiddenScenes
        studio.saveString("scenes/showHidden", showHiddenScenes ? "true" : "false")
        refreshAssetResults()
    }

    function toggleSceneHidden(sceneCode, hideScene) {
        let next = hiddenSceneCodes.slice(0)
        const index = next.indexOf(sceneCode)
        if (hideScene && index < 0) next.push(sceneCode)
        else if (!hideScene && index >= 0) next.splice(index, 1)
        hiddenSceneCodes = next
        studio.saveStringList("scenes/hiddenCodes", next)
        for (let i = 0; i < sceneCatalogRows.length; ++i) {
            if (sceneCatalogRows[i].sceneCode === sceneCode) {
                sceneCatalogRows[i].hidden = hideScene
                for (let j = 0; j < assetCatalog.count; ++j) {
                    if (assetCatalog.get(j).sceneCode === sceneCode) {
                        assetCatalog.setProperty(j, "hidden", hideScene)
                        break
                    }
                }
                break
            }
        }
        refreshAssetResults()
        studio.setStatus((hideScene ? "Hidden " : "Restored ") + sceneCode + " scene preset")
    }

    Connections {
        target: studio
        function onGameFavoritesLoaded(reportJson) {
            window.refreshGameFavoritesFromBridge(reportJson)
        }
        function onSongsLoaded(rowsJson) {
            const rows = window.parseRowsPayload(rowsJson, "Song catalog")
            if (rows === null) return
            songCatalogRows = prepareSongRows(rows)
            songSortedRowsCache = ({ "Song title": songCatalogRows })
            let genres = ["All genres"]
            const genreSet = new Set()
            for (let i = 0; i < rows.length; ++i) {
                const genre = rows[i].genre || "Unknown / Unclassified"
                if (!genreSet.has(genre)) { genreSet.add(genre); genres.push(genre) }
            }
            genres.sort((a, b) => a === "All genres" ? -1 : b === "All genres" ? 1 : a.localeCompare(b))
            genreOptions = genres
            if (genreOptions.indexOf(genreFilter) < 0) genreFilter = "All genres"
            const validSongIds = new Set(rows.map(function(row) { return row.songId }))
            const keep = selectedSongIds.filter(function(id) { return validSongIds.has(id) })
            selectedSongIds = keep
            if (rows.length > 0 && !findSong(activeSongId)) activateSong(rows[0].songId)
            refreshSongResults()
        }
        function onSongsPatched(rowsJson) {
            const rows = window.parseRowsPayload(rowsJson, "Updated song records")
            if (rows === null || rows.length === 0) return
            const patchedRows = window.prepareSongRows(rows)
            const replacementById = Object.create(null)
            for (let i = 0; i < patchedRows.length; ++i)
                replacementById[String(patchedRows[i].songId)] = patchedRows[i]
            const nextCatalog = songCatalogRows.slice()
            const seenIds = Object.create(null)
            for (let i = 0; i < nextCatalog.length; ++i) {
                const id = String(nextCatalog[i].songId)
                const replacement = replacementById[id]
                if (replacement) nextCatalog[i] = replacement
                seenIds[id] = true
            }
            for (let i = 0; i < patchedRows.length; ++i) {
                const id = String(patchedRows[i].songId)
                if (!seenIds[id]) nextCatalog.push(patchedRows[i])
            }
            songCatalogRows = nextCatalog
            songSortedRowsCache = ({ "Song title": songCatalogRows })
            refreshSongResults()
        }
        function onAssetsLoaded(rowsJson) {
            const rows = window.parseRowsPayload(rowsJson, "Video library")
            if (rows === null) return
            window.seedScenePlaceholders()
            assetCatalog.clear()
            for (let s = 0; s < sceneCatalogRows.length; ++s) {
                const sceneRow = Object.assign({}, sceneCatalogRows[s])
                sceneRow.hidden = hiddenSceneCodes.indexOf(sceneRow.sceneCode) >= 0
                sceneCatalogRows[s].hidden = sceneRow.hidden
                assetCatalog.append(sceneRow)
            }
            let collections = ["All collections", "Scene Presets"]
            for (let j = 0; j < rows.length; ++j) {
                assetCatalog.append(rows[j])
                if (collections.indexOf(rows[j].collection) < 0) collections.push(rows[j].collection)
            }
            collections.sort((a, b) => a === "All collections" ? -1 : b === "All collections" ? 1 : a.localeCompare(b))
            collectionOptions = collections
            if (collectionOptions.indexOf(collectionFilter) < 0) collectionFilter = "All collections"

            selectedVisualizerIds = retainAssetIds(selectedVisualizerIds, "Visualizer", rows)
            selectedChopIds = retainAssetIds(selectedChopIds, "Chop", rows)
            selectedReelIds = retainAssetIds(selectedReelIds, "Generated Reel", rows)
            selectedMusicVideoIds = retainAssetIds(selectedMusicVideoIds, "Music Video", rows)
            selectedSceneIds = retainAssetIds(selectedSceneIds, "Scene", sceneCatalogRows)
            refreshAssetResults()
        }
        function onSongScanProgress(current, total, name) {
            studio.setStatus("Scanning songs " + current + " / " + total + " · " + name)
        }
        function onVideoScanProgress(current, total, name) {
            studio.setStatus("Video library scan " + current + " / " + total + " · " + name)
        }
        function onVideoAssetRenameCompleted(resultJson) {
            let result = {}
            try { result = JSON.parse(resultJson) } catch (error) {
                window.showNotice("Rename completed", "The files were renamed, but the completion summary could not be read: " + error)
                return
            }
            const pathMap = Object.create(null)
            for (let i = 0; i < (result.mapping || []).length; ++i) {
                const item = result.mapping[i]
                pathMap[String(item.oldPath)] = String(item.newPath)
            }
            function remapSelection(ids) {
                return ids.map(function(id) { return pathMap[String(id)] || id })
            }
            selectedVisualizerIds = remapSelection(selectedVisualizerIds)
            selectedChopIds = remapSelection(selectedChopIds)
            collectionFilter = "All collections"
            studio.saveString("filters/collection", collectionFilter)
            window.showNotice(
                "Video assets renamed",
                result.count + " file(s) renamed. Existing thumbnails were reused; "
                + (result.sourceManifestFilesMoved || 0) + " source manifest(s) preserved; "
                + (result.tjaFilesUpdated || 0) + " TJA reference(s) updated."
                + ((result.warnings && result.warnings.length) ? "\n\nWarnings:\n• " + result.warnings.join("\n• ") : "")
            )
        }
        function onVideoAssetRenameFailed(message) {
            window.showNotice("Video asset rename failed", message)
        }
        function onTjaEditCompleted(summaryJson) {
            try {
                const result = JSON.parse(summaryJson)
                const backups = result.backupPaths || []
                let body = (result.summaryText || "TJA write completed.")
                if (backups.length > 0) {
                    body += "\n\nBackups created:\n" + backups.slice(0, 8).map(function(path) { return path.split(/[\\/]/).pop() }).join("\n")
                    if (backups.length > 8) body += "\n…and " + (backups.length - 8) + " more."
                }
                window.showNotice(result.operation === "song metadata" ? "TJA metadata saved" : "Assignment removed", body)
            } catch (error) {
                window.showNotice("TJA files updated", "The write completed, but its summary could not be decoded: " + error)
            }
        }
        function onTjaEditFailed(message) {
            window.showNotice("TJA edit failed", message)
        }
        function onScanFailed(message) {
            window.showNotice("Library scan failed", message)
        }
        function onExportProgress(current, total, name) {
            window.exportProgressCurrent = current
            window.exportProgressTotal = total
            window.exportProgressText = name
        }
        function onExportPrepared(summaryJson) {
            exportCanCancel = false
            exportProgressDialog.close()
            try {
                const summary = JSON.parse(summaryJson)
                window.preparedExportToken = summary.token || ""
                window.exportReviewChangedCount = Number(summary.changedCount || 0)
                window.exportReviewText = summary.summaryText || "No review details were returned."
                exportReviewDialog.open()
            } catch (error) {
                window.showNotice("Assignment review could not be read", String(error))
            }
        }
        function onExportPreparationFailed(message) {
            exportCanCancel = false
            exportCancelRequested = false
            exportProgressDialog.close()
            window.showNotice("Background assignment could not be prepared", message)
        }
        function onExportPreparationCancelled() {
            exportCanCancel = false
            exportCancelRequested = false
            exportProgressDialog.close()
            studio.scanVideos()
            window.showNotice("Background build cancelled", "The active FFmpeg render was stopped and any incomplete output was removed. Completed background files were retained in Generated_Reels for reuse. No TJA files were changed.")
        }
        function onExportApplyFinished(resultJson) {
            exportCanCancel = false
            exportProgressDialog.close()
            window.preparedExportToken = ""
            try {
                const result = JSON.parse(resultJson)
                window.showNotice("Background assignment applied", result.summaryText || "TJA update completed.")
            } catch (error) {
                window.showNotice("TJA update complete", "The update finished, but its summary could not be decoded: " + error)
            }
        }
        function onExportApplyFailed(message) {
            exportCanCancel = false
            exportProgressDialog.close()
            window.showNotice("TJA update was not applied", message)
        }
        function onRecentTagsChanged() {
            try { window.recentTags = JSON.parse(studio.recentTagsJson || "[]") }
            catch (error) { window.recentTags = [] }
        }
        function onFavoritesChanged() {
            window.refreshFavoritesFromBridge()
            window.refreshSongResults()
            window.refreshAssetResults()
        }
    }

    Timer {
        id: splitPersistTimer
        interval: 320
        repeat: false
        onTriggered: {
            if (songBrowserPane.width > 0)
                studio.saveInt("layout/songPaneWidth", Math.round(songBrowserPane.width / window.s))
        }
    }

    Component.onCompleted: {
        try { assignmentDrafts = JSON.parse(studio.loadString("session/assignmentDrafts", "{}")) }
        catch (error) { assignmentDrafts = ({}) }
        if (["Studio", "Video Chop", "Settings"].indexOf(activePage) < 0) activePage = "Studio"
        studio.saveString("ui/activePage", activePage)
        if (themeOptions.indexOf(themeName) < 0) {
            themeName = "Taiko Signal"
            studio.saveString("ui/theme", themeName)
        }
        if (["Scenes", "Visualizers", "Generated Reels", "Music Videos", "Chops"].indexOf(currentAssetTab) < 0) currentAssetTab = "Visualizers"
        if (currentAssetTab === "Scenes" && collectionFilter !== "All collections") {
            collectionFilter = "All collections"
            studio.saveString("filters/collection", collectionFilter)
        }
        if (["Scene", "Visualizer", "Generated Reel", "Music Video", "Chop"].indexOf(activeBackgroundMode) < 0) activeBackgroundMode = "Visualizer"
        if (["List", "Folder Tree"].indexOf(songBrowserMode) < 0) songBrowserMode = "List"
        if (assetSort === "Recommended") {
            assetSort = "Library Order"
            studio.saveString("filters/assetSort", assetSort)
        }
        try { recentTags = JSON.parse(studio.recentTagsJson || "[]") } catch (error) { recentTags = [] }
        refreshFavoritesFromBridge()
        studio.refreshGameFavorites()
        // Seed the complete scene gallery before asynchronous video scanning begins.
        // onAssetsLoaded() reattaches these same rows after refreshing video records.
        seedScenePlaceholders()
        refreshSongResults()
        refreshAssetResults()
        if (activeSongId === "") activeSongId = ""
        Qt.callLater(function() {
            if (studio.songsConfigured) {
                // SQLite cache loads immediately; timestamp checking and changed-chart
                // parsing then run in the background.
                studio.loadCachedSongs()
                studio.scanSongs()
            }
            if (studio.videosConfigured) studio.scanVideos()
        })
    }

    onWidthChanged: {
        if (visibility === Window.Windowed && width >= minimumWidth) studio.saveInt("window/width", width)
    }
    onHeightChanged: {
        if (visibility === Window.Windowed && height >= minimumHeight) studio.saveInt("window/height", height)
    }

    header: Rectangle {
        color: "#000000"
        border.color: "#292929"
        height: window.p(68)
        implicitHeight: window.p(68)
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: window.p(22)
            anchors.rightMargin: window.p(20)
            spacing: window.p(16)

            Rectangle {
                Layout.preferredWidth: window.p(40)
                Layout.preferredHeight: window.p(40)
                radius: 0
                color: "#080808"
                border.color: "#303030"
                clip: true
                Image {
                    anchors.fill: parent
                    anchors.margins: window.p(2)
                    source: studio.brandIconUrl
                    visible: studio.brandIconUrl.length > 0
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    smooth: true
                }
                Text { anchors.centerIn: parent; text: "T"; color: window.accentPrimary; font.pixelSize: window.p(22); font.bold: true; visible: studio.brandIconUrl.length === 0 }
            }
            ColumnLayout {
                spacing: 0
                Text { text: "TJAScener"; color: "#F0F0F0"; font.pixelSize: window.p(16); font.bold: true }
                Text { text: "BACKGROUND STUDIO"; color: "#8B8B8B"; font.pixelSize: window.p(8); font.bold: true; font.letterSpacing: 1.6 }
            }
            Rectangle { Layout.preferredWidth: 1; Layout.preferredHeight: window.p(30); color: "#242424" }

            RowLayout {
                spacing: window.p(4)
                Repeater {
                    model: ["Studio", "Video Chop", "Settings"]
                    delegate: Button {
                        required property string modelData
                        text: modelData
                        onClicked: window.navigate(modelData)
                        background: Rectangle {
                            radius: 0
                            color: window.activePage === modelData ? window.accentPrimary : (parent.hovered ? "#151515" : "transparent")
                            border.width: window.activePage === modelData ? 1 : 0
                            border.color: window.activePage === modelData ? window.accentPrimary : "transparent"
                        }
                        contentItem: Text {
                            text: parent.text
                            color: window.activePage === modelData ? "#000000" : "#C0C0C0"
                            font.pixelSize: window.p(11)
                            font.bold: window.activePage === modelData
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                    }
                }
            }
            Item { Layout.fillWidth: true }

            Rectangle {
                radius: 0
                color: "#080808"
                border.color: "#292929"
                Layout.preferredHeight: window.p(34)
                Layout.preferredWidth: window.p(124)
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: window.p(4)
                    spacing: window.p(3)
                    ToolButton {
                        text: "−"
                        onClicked: window.setScale(window.scalePercent - 5)
                        Layout.fillWidth: true
                        background: Rectangle { radius: 0; color: parent.hovered ? "#1A1A1A" : "transparent" }
                        contentItem: Text { text: parent.text; color: "#DEDEDE"; font.pixelSize: window.p(16); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                    Text { text: window.scalePercent + "%"; color: "#CFD8E0"; font.pixelSize: window.p(10); font.bold: true }
                    ToolButton {
                        text: "+"
                        onClicked: window.setScale(window.scalePercent + 5)
                        Layout.fillWidth: true
                        background: Rectangle { radius: 0; color: parent.hovered ? "#1A1A1A" : "transparent" }
                        contentItem: Text { text: parent.text; color: "#DEDEDE"; font.pixelSize: window.p(16); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }
            }
            Rectangle {
                radius: 0
                color: "#0A0900"
                border.color: window.accentPrimary
                Layout.preferredWidth: window.p(98)
                Layout.preferredHeight: window.p(29)
                RowLayout {
                    anchors.centerIn: parent
                    spacing: window.p(6)
                    Rectangle { width: window.p(6); height: window.p(6); radius: 0; color: window.accentPrimary }
                    Text { text: (studio.songsConfigured || studio.videosConfigured) ? "LOCAL DATA" : "SETUP"; color: window.accentPrimary; font.pixelSize: window.p(8); font.bold: true; font.letterSpacing: 0.8 }
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: window.p(16)
        spacing: window.p(10)

        StackLayout {
            id: pageStack
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: window.activePage === "Studio" ? 0 : window.activePage === "Video Chop" ? 1 : 2

            Item {
                ColumnLayout {
                    anchors.fill: parent
                    spacing: window.p(10)
                    SplitView {
                        id: studioSplit
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        orientation: Qt.Horizontal
                        handle: Rectangle {
                            implicitWidth: window.p(11)
                            color: "#000000"
                            Rectangle { anchors.centerIn: parent; width: window.p(2); height: window.p(54); radius: 0; color: studioSplit.resizing ? window.accentPrimary : window.accentSecondary }
                            Rectangle { anchors.centerIn: parent; width: window.p(6); height: window.p(6); radius: 0; color: "#000000"; border.color: studioSplit.resizing ? window.accentPrimary : window.accentSecondary; visible: !studioSplit.resizing }
                        }
                        SongBrowserPane {
                            id: songBrowserPane
                            app: window
                            recentTags: window.recentTags
                            scalePercent: window.scalePercent
                            accentPrimary: window.accentPrimary
                            accentSecondary: window.accentSecondary
                            SplitView.preferredWidth: window.p(studio.loadInt("layout/songPaneWidth", 420))
                            SplitView.minimumWidth: window.p(310)
                            SplitView.maximumWidth: window.p(600)
                            onWidthChanged: if (studioSplit.resizing) splitPersistTimer.restart()
                        }
                        AssetBrowserPane {
                            app: window
                            recentTags: window.recentTags
                            scalePercent: window.scalePercent
                            accentPrimary: window.accentPrimary
                            accentSecondary: window.accentSecondary
                            showTabs: true
                            SplitView.preferredWidth: window.p(870)
                            SplitView.minimumWidth: window.p(500)
                            SplitView.fillWidth: true
                        }
                    }

                }
            }


            Item {
                VideoChopPage {
                    anchors.fill: parent
                    scalePercent: window.scalePercent
                    accentPrimary: window.accentPrimary
                    accentSecondary: window.accentSecondary
                }
            }

            Item {
                Rectangle { anchors.fill: parent; radius: 0; color: "#050505"; border.color: "#292929" }
                ScrollView {
                    anchors.fill: parent
                    anchors.margins: window.p(8)
                    clip: true
                    contentWidth: availableWidth
                    ColumnLayout {
                    width: parent.width - window.p(40)
                    x: window.p(20)
                    y: window.p(20)
                    spacing: window.p(18)
                    Text { text: "PREFERENCES"; color: "#EEEEEE"; font.pixelSize: window.p(20); font.bold: true }
                    Text { text: "Tune the workspace for your monitor. These settings are saved locally."; color: "#A0A0A0"; font.pixelSize: window.p(11) }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: window.p(165)
                        radius: 0
                        color: "#080808"
                        border.color: "#292929"
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: window.p(18)
                            spacing: window.p(10)
                            RowLayout {
                                Text { text: "Interface scale"; color: "#E0E7ED"; font.pixelSize: window.p(13); font.bold: true }
                                Item { Layout.fillWidth: true }
                                Text { text: window.scalePercent + "%"; color: window.accentPrimary; font.pixelSize: window.p(14); font.bold: true }
                            }
                            Slider {
                                id: scaleSlider
                                Layout.fillWidth: true
                                from: 80; to: 180; stepSize: 5
                                value: window.scalePercent
                                onMoved: window.setScale(value)
                            }
                            RowLayout {
                                Text { text: "Compact"; color: "#8A8A8A"; font.pixelSize: window.p(9) }
                                Item { Layout.fillWidth: true }
                                Text { text: "Large"; color: "#8A8A8A"; font.pixelSize: window.p(9) }
                                Button {
                                    text: "Reset to 125%"
                                    onClicked: window.setScale(125)
                                    background: Rectangle { radius: 0; color: "#000000"; border.color: window.accentSecondary }
                                    contentItem: Text { text: parent.text; color: "#D0D0D0"; font.pixelSize: window.p(11); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                }
                            }
                        }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: window.p(154)
                        radius: 0
                        color: "#080808"
                        border.color: "#292929"
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: window.p(18)
                            spacing: window.p(8)
                            Text { text: "Theme"; color: "#E0E7ED"; font.pixelSize: window.p(13); font.bold: true }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: window.p(12)
                                ComboBox {
                                    id: themeSelector
                                    Layout.preferredWidth: window.p(250)
                                    Layout.preferredHeight: window.p(42)
                                    model: window.themeOptions
                                    currentIndex: Math.max(0, find(window.themeName))
                                    font.pixelSize: window.p(11)
                                    palette.text: "#EEEEEE"
                                    palette.buttonText: "#EEEEEE"
                                    background: Rectangle { radius: 0; color: "#000000"; border.color: window.accentPrimary }
                                    onActivated: {
                                        window.themeName = currentText
                                        studio.saveString("ui/theme", currentText)
                                    }
                                }
                                Rectangle { width: window.p(22); height: window.p(22); color: window.accentPrimary; border.color: "#FFFFFF"; border.width: 1 }
                                Rectangle { width: window.p(22); height: window.p(22); color: window.accentSecondary; border.color: "#777777"; border.width: 1 }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text { text: window.themeName.toUpperCase(); color: "#FFFFFF"; font.pixelSize: window.p(11); font.bold: true }
                                    Text { text: "BLACK SURFACES  /  HARD EDGES  /  RESTRICTED SIGNAL ACCENTS"; color: window.accentSecondary; font.pixelSize: window.p(8); font.bold: true; font.letterSpacing: 0.5; wrapMode: Text.WordWrap }
                                }
                            }
                        }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: window.p(236)
                        radius: 0
                        color: "#080808"
                        border.color: "#292929"
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: window.p(18)
                            spacing: window.p(10)
                            Text { text: "LIBRARY LOCATIONS"; color: "#E0E7ED"; font.pixelSize: window.p(14); font.bold: true }
                            RowLayout {
                                Layout.fillWidth: true
                                Text { text: "Songs"; color: "#B4B4B4"; font.pixelSize: window.p(12); Layout.preferredWidth: window.p(108) }
                                Text { text: studio.songsRoot.length ? studio.songsRoot : "Not configured"; color: "#D8D8D8"; font.pixelSize: window.p(12); elide: Text.ElideMiddle; Layout.fillWidth: true }
                                Button {
                                    text: "Browse…"
                                    Layout.preferredWidth: window.p(108)
                                    Layout.preferredHeight: window.p(42)
                                    onClicked: studio.chooseDirectory("songs")
                                    background: Rectangle {
                                        radius: 0
                                        color: "#101010"
                                        border.color: "#333333"
                                    }
                                    contentItem: Text {
                                        text: parent.text
                                        color: "#D8D8D8"
                                        font.pixelSize: window.p(12)
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                                Button {
                                    text: "Scan"
                                    Layout.preferredWidth: window.p(82)
                                    Layout.preferredHeight: window.p(42)
                                    onClicked: studio.scanSongs()
                                    background: Rectangle {
                                        radius: 0
                                        color: "#151200"
                                        border.color: "#4F8C37"
                                    }
                                    contentItem: Text {
                                        text: parent.text
                                        color: "#FFFFFF"
                                        font.pixelSize: window.p(12)
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                                Button {
                                    text: "Rebuild"
                                    Layout.preferredWidth: window.p(84)
                                    Layout.preferredHeight: window.p(42)
                                    onClicked: studio.rebuildSongIndex()
                                    ToolTip.visible: hovered
                                    ToolTip.text: "Force a full TJA re-index. Use after major catalog or parser changes."
                                    background: Rectangle {
                                        radius: 0
                                        color: parent.hovered ? "#25100A" : "#080808"
                                        border.color: parent.hovered ? "#EF451A" : "#5A2B1E"
                                    }
                                    contentItem: Text {
                                        text: parent.text
                                        color: "#EF704F"
                                        font.pixelSize: window.p(11)
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Text { text: "VideoLibrary"; color: "#B4B4B4"; font.pixelSize: window.p(12); Layout.preferredWidth: window.p(108) }
                                Text { text: studio.videosRoot.length ? studio.videosRoot : "Not configured"; color: "#D8D8D8"; font.pixelSize: window.p(12); elide: Text.ElideMiddle; Layout.fillWidth: true }
                                Button {
                                    text: "Browse…"
                                    Layout.preferredWidth: window.p(108)
                                    Layout.preferredHeight: window.p(42)
                                    onClicked: studio.chooseDirectory("videos")
                                    background: Rectangle {
                                        radius: 0
                                        color: "#101010"
                                        border.color: "#333333"
                                    }
                                    contentItem: Text {
                                        text: parent.text
                                        color: "#D8D8D8"
                                        font.pixelSize: window.p(12)
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                                Button {
                                    text: "Scan"
                                    Layout.preferredWidth: window.p(82)
                                    Layout.preferredHeight: window.p(42)
                                    onClicked: studio.scanVideos()
                                    background: Rectangle {
                                        radius: 0
                                        color: "#151200"
                                        border.color: "#4F8C37"
                                    }
                                    contentItem: Text {
                                        text: parent.text
                                        color: "#FFFFFF"
                                        font.pixelSize: window.p(12)
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                            }
                            Text { text: "The icon is loaded from tjascener.ico (preferred) or tjascener.png in the parent TJAScener folder."; color: "#8B8B8B"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: window.p(118)
                        radius: 0
                        color: "#080808"
                        border.color: "#292929"
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: window.p(18)
                            spacing: window.p(7)
                            Text { text: "INTEGRATION STATUS"; color: "#E0E7ED"; font.pixelSize: window.p(13); font.bold: true }
                            Text { text: "Studio · Song catalog, scene library and background assignments connected"; color: "#FCE92B"; font.pixelSize: window.p(10); font.bold: true }
                            Text { text: "Song headers are indexed in a local SQLite cache. Only changed charts are reparsed; background assignment plans, favorites and app-only metadata are stored locally. Applying changes creates protected TJA backups."; color: "#A0A0A0"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                    }
                    Item { Layout.fillHeight: true }
                    }
                }
            }
        }

        Rectangle {
            id: persistentSelectionBar
            Layout.fillWidth: true
            Layout.preferredHeight: window.p(94)
            visible: window.activePage === "Studio"
                || window.selectedSongIds.length > 0
                || window.totalSelectedAssetCount() > 0
            radius: 0
            color: "#050505"
            border.color: "#343434"
            RowLayout {
                anchors.fill: parent
                anchors.margins: window.p(8)
                spacing: window.p(10)

                ColumnLayout {
                    Layout.preferredWidth: window.p(174)
                    spacing: window.p(2)
                    Text {
                        text: "WORKING SET"
                        color: "#A0A0A0"
                        font.pixelSize: window.p(10)
                        font.bold: true
                        font.letterSpacing: 1
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: window.p(4)
                        Text {
                            text: window.selectedSongIds.length + " songs selected"
                            color: "#F0F0F0"
                            font.pixelSize: window.p(15)
                            font.bold: true
                            Layout.fillWidth: true
                        }
                        Button {
                            visible: window.selectedSongIds.length > 0
                            text: "×"
                            ToolTip.visible: hovered
                            ToolTip.text: "Clear selected songs"
                            Layout.preferredWidth: window.p(25)
                            Layout.preferredHeight: window.p(25)
                            padding: 0
                            onClicked: window.clearSongSelection()
                            background: Rectangle {
                                color: parent.hovered ? "#341511" : "#101010"
                                border.color: "#7A3028"
                            }
                            contentItem: Text {
                                text: parent.text
                                color: "#EF725F"
                                font.pixelSize: window.p(19)
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                        }
                    }
                    Text {
                        text: window.totalSelectedAssetCount() + " background asset(s) selected"
                        color: "#B8B8B8"
                        font.pixelSize: window.p(12)
                    }
                }

                Rectangle { Layout.preferredWidth: 1; Layout.fillHeight: true; color: "#343434" }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: window.p(3)
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: window.p(4)
                        Text {
                            text: "PERSISTENT SELECTION"
                            color: "#A0A0A0"
                            font.pixelSize: window.p(10)
                            font.bold: true
                            font.letterSpacing: 1
                            Layout.fillWidth: true
                        }
                        Button {
                            visible: window.totalSelectedAssetCount() > 0
                            text: "×"
                            ToolTip.visible: hovered
                            ToolTip.text: "Clear all selected background assets"
                            Layout.preferredWidth: window.p(23)
                            Layout.preferredHeight: window.p(23)
                            padding: 0
                            onClicked: window.clearAllAssetSelections()
                            background: Rectangle {
                                color: parent.hovered ? "#341511" : "#101010"
                                border.color: "#7A3028"
                            }
                            contentItem: Text {
                                text: parent.text
                                color: "#EF725F"
                                font.pixelSize: window.p(18)
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                        }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: window.p(5)
                        Repeater {
                            model: window.selectedAssetEntries().slice(0, 5)
                            delegate: Rectangle {
                                required property var modelData
                                id: persistentAssetChip
                                radius: 0
                                color: "#101010"
                                border.color: "#414141"
                                height: window.p(30)
                                width: persistentChipRow.implicitWidth + window.p(8)
                                RowLayout {
                                    id: persistentChipRow
                                    anchors.fill: parent
                                    anchors.leftMargin: window.p(6)
                                    anchors.rightMargin: window.p(3)
                                    spacing: window.p(3)
                                    Text {
                                        text: modelData.assetType + " · " + modelData.title
                                        color: "#E0E0E0"
                                        font.pixelSize: window.p(11)
                                        elide: Text.ElideRight
                                        Layout.preferredWidth: Math.min(implicitWidth, window.p(175))
                                        Layout.maximumWidth: window.p(175)
                                    }
                                    Button {
                                        text: "×"
                                        ToolTip.visible: hovered
                                        ToolTip.text: "Remove " + modelData.title + " from selection"
                                        Layout.preferredWidth: window.p(23)
                                        Layout.preferredHeight: window.p(24)
                                        padding: 0
                                        onClicked: window.removePersistentAssetSelection(modelData.assetId, modelData.assetType)
                                        background: Rectangle {
                                            color: parent.hovered ? "#341511" : "transparent"
                                            border.color: parent.hovered ? "#7A3028" : "transparent"
                                        }
                                        contentItem: Text {
                                            text: parent.text
                                            color: "#EF725F"
                                            font.pixelSize: window.p(18)
                                            horizontalAlignment: Text.AlignHCenter
                                            verticalAlignment: Text.AlignVCenter
                                        }
                                    }
                                }
                            }
                        }
                        Text {
                            visible: window.totalSelectedAssetCount() === 0
                            text: "Choose a scene or video to add it to the persistent selection."
                            color: "#40A7FF"
                            font.pixelSize: window.p(11)
                        }
                        Text {
                            visible: window.selectedAssetEntries().length > 5
                            text: "+" + (window.selectedAssetEntries().length - 5) + " more"
                            color: "#A0A0A0"
                            font.pixelSize: window.p(11)
                        }
                    }
                }

                ColumnLayout {
                    Layout.alignment: Qt.AlignVCenter
                    Layout.preferredWidth: window.p(250)
                    spacing: window.p(4)
                    Text {
                        text: window.selectedSongIds.length + " SONG(S) SELECTED  /  "
                            + window.totalSelectedAssetCount() + " BACKGROUND ASSET(S) SELECTED"
                        color: "#B8B8B8"
                        font.pixelSize: window.p(10)
                        font.bold: true
                        visible: window.selectedSongIds.length > 0
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    Button {
                        text: "ASSIGN BG VIDEO / SCENE  →"
                        onClicked: window.openExportDialog()
                        enabled: window.selectedSongIds.length > 0
                        Layout.fillWidth: true
                        Layout.preferredHeight: window.p(38)
                        padding: window.p(2)
                        background: Rectangle {
                            radius: 0
                            color: parent.enabled ? window.accentPrimary : "#262626"
                            border.color: parent.enabled ? window.accentPrimary : "#444444"
                        }
                        contentItem: Text {
                            text: parent.text
                            color: parent.enabled ? "#000000" : "#777777"
                            font.pixelSize: window.p(13)
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: studio.batchOperationActive ? window.p(48) : window.p(38)
            radius: 0
            color: "#000000"
            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: window.p(10)
                anchors.rightMargin: window.p(10)
                anchors.topMargin: window.p(3)
                anchors.bottomMargin: window.p(3)
                spacing: window.p(2)
                RowLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Text {
                        text: studio.batchOperationActive
                            ? "WORKING · " + studio.batchOperationTitle
                            : studio.statusMessage
                        color: studio.batchOperationActive ? window.accentPrimary : "#C8C8C8"
                        font.pixelSize: window.p(18)
                        font.bold: studio.batchOperationActive
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Text {
                        visible: studio.batchOperationActive
                        text: studio.batchOperationTotal > 0
                            ? studio.batchOperationCurrent.toLocaleString() + " / " + studio.batchOperationTotal.toLocaleString()
                            : "IN PROGRESS"
                        color: "#E0E0E0"
                        font.pixelSize: window.p(12)
                        font.bold: true
                    }
                    Text {
                        visible: !studio.batchOperationActive
                        text: "Assignment plans and UI preferences persist locally"
                        color: "#8795A1"
                        font.pixelSize: window.p(12)
                    }
                }
                RowLayout {
                    visible: studio.batchOperationActive
                    Layout.fillWidth: true
                    spacing: window.p(8)
                    Text {
                        text: studio.batchOperationStage + (studio.batchOperationDetail.length ? " · " + studio.batchOperationDetail : "")
                        color: "#AAB7C2"
                        font.pixelSize: window.p(11)
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Text {
                        text: studio.batchOperationPercent >= 0 ? studio.batchOperationPercent + "%" : ""
                        color: window.accentSecondary
                        font.pixelSize: window.p(11)
                        font.bold: true
                    }
                }
                Rectangle {
                    visible: studio.batchOperationActive
                    Layout.fillWidth: true
                    Layout.preferredHeight: window.p(5)
                    color: "#202020"
                    Rectangle {
                        height: parent.height
                        width: studio.batchOperationPercent >= 0
                            ? parent.width * Math.max(0, Math.min(100, studio.batchOperationPercent)) / 100
                            : parent.width * 0.08
                        color: window.accentSecondary
                    }
                }
            }
        }

    }

    ExportOptionsDialog {
        id: exportDialog
        scalePercent: window.scalePercent
        accentPrimary: window.accentPrimary
        accentSecondary: window.accentSecondary
        onConfigurationAccepted: function(sourceMode, sequenceMode, visualizerOutputMode, distributionMode, useAudioDuration, fallbackDuration, trimToSongDuration, loopShortVideos, videoOffsetSeconds, fadeInFromBlack, fadeInDurationMs, replaceExisting) {
            const readyForReview = window.acceptExportConfiguration(sourceMode, sequenceMode, visualizerOutputMode, distributionMode, useAudioDuration, fallbackDuration, trimToSongDuration, loopShortVideos, videoOffsetSeconds, fadeInFromBlack, fadeInDurationMs, replaceExisting)
            exportDialog.close()
            if (readyForReview) Qt.callLater(function() { exportSelectionReviewDialog.open() })
        }
    }

    Dialog {
        id: exportSelectionReviewDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(860), window.width - window.p(48))
        height: Math.min(window.p(760), window.height - window.p(48))
        title: "Review Export Selections"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        background: Rectangle { radius: 0; color: "#050505"; border.width: 2; border.color: window.accentPrimary }
        contentItem: ColumnLayout {
            spacing: window.p(10)
            RowLayout {
                Layout.fillWidth: true
                Text { text: "EXPORT CHECKLIST"; color: window.accentPrimary; font.pixelSize: window.p(16); font.bold: true; font.letterSpacing: 0.8; Layout.fillWidth: true }
                Text { text: "STEP 1 / 3"; color: window.accentSecondary; font.pixelSize: window.p(10); font.bold: true }
            }
            Text {
                text: window.pendingExportPlan.mode === "Scene preset"
                    ? "No video is rendered for a scene preset. Confirm the songs and scene selection before staging the TJA changes."
                    : "Nothing is rendered yet. Uncheck anything that should not be included in this batch. The confirmed checklist becomes the active selection."
                color: "#A0A0A0"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            Text {
                visible: window.pendingExportPlan.mode === "Visualizer reel"
                text: window.pendingExportPlan.visualizerOutputMode === "One separate reel per song"
                    ? "EXPECTED MEDIA OUTPUT · " + window.exportReviewCount(exportReviewSongRows) + " MP4 file(s) — one unique reel per checked song. " + (window.pendingExportPlan.useAudioDuration ? "Each reel uses that song's audio duration." : "Each reel uses the fixed fallback length " + window.pendingExportPlan.fallbackDuration + ".")
                    : "EXPECTED MEDIA OUTPUT · 1 MP4 file shared by " + window.exportReviewCount(exportReviewSongRows) + " checked song(s). " + (window.pendingExportPlan.useAudioDuration ? "The reel uses the longest selected song's audio duration." : "The reel uses the fixed fallback length " + window.pendingExportPlan.fallbackDuration + ".") + " No per-song duplicates will be rendered."
                color: window.accentPrimary; font.pixelSize: window.p(10); font.bold: true; wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                ScrollBar.vertical.policy: ScrollBar.AsNeeded
                ColumnLayout {
                    width: parent.width - window.p(18)
                    spacing: window.p(12)
                    Rectangle {
                        Layout.fillWidth: true
                        color: "#090909"
                        border.color: "#303030"
                        implicitHeight: songsReviewColumn.implicitHeight + window.p(24)
                        ColumnLayout {
                            id: songsReviewColumn
                            anchors.left: parent.left; anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: window.p(12)
                            spacing: window.p(7)
                            RowLayout {
                                Layout.fillWidth: true
                                Text { text: "SONGS · ALWAYS INCLUDED IN REVIEW"; color: window.accentSecondary; font.pixelSize: window.p(11); font.bold: true; Layout.fillWidth: true }
                                Text { text: window.exportReviewCount(exportReviewSongRows) + " / " + exportReviewSongRows.count; color: "#E0E0E0"; font.pixelSize: window.p(10); font.bold: true }
                                Button {
                                    text: "ALL"
                                    onClicked: { window.setExportReviewAll(exportReviewSongRows, true) }
                                    background: Rectangle { color: "#080808"; border.color: "#444444" }
                                    contentItem: Text {
                                        text: parent.text
                                        color: "#BBBBBB"
                                        font.pixelSize: window.p(8)
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                                Button {
                                    text: "NONE"
                                    onClicked: { window.setExportReviewAll(exportReviewSongRows, false) }
                                    background: Rectangle { color: "#080808"; border.color: "#444444" }
                                    contentItem: Text {
                                        text: parent.text
                                        color: "#BBBBBB"
                                        font.pixelSize: window.p(8)
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                            }
                            Repeater {
                                model: exportReviewSongRows
                                delegate: RowLayout {
                                    required property string songId
                                    required property string title
                                    required property string artist
                                    required property bool include
                                    Layout.fillWidth: true
                                    spacing: window.p(6)
                                    CheckBox {
                                        checked: include
                                        onToggled: exportReviewSongRows.setProperty(index, "include", checked)
                                        indicator: Rectangle { implicitWidth: window.p(16); implicitHeight: window.p(16); radius: 0; color: parent.checked ? window.accentPrimary : "#050505"; border.color: parent.checked ? window.accentPrimary : "#666666"; Text { anchors.centerIn: parent; text: parent.parent.checked ? "✓" : ""; color: "#000000"; font.pixelSize: window.p(12); font.bold: true } }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 1
                                        Text { text: title; color: "#E8E8E8"; font.pixelSize: window.p(10); elide: Text.ElideRight; Layout.fillWidth: true }
                                        Text { text: artist; color: "#777777"; font.pixelSize: window.p(8); elide: Text.ElideRight; Layout.fillWidth: true }
                                    }
                                }
                            }
                        }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        color: "#090909"
                        border.color: "#303030"
                        implicitHeight: assetsReviewColumn.implicitHeight + window.p(24)
                        ColumnLayout {
                            id: assetsReviewColumn
                            anchors.left: parent.left; anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: window.p(12)
                            spacing: window.p(7)
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    text: window.pendingExportPlan.mode === "Scene preset" ? "SCENE PRESET · QUICK TJA FLAG" : "SELECTED VIDEO ASSETS · " + String(window.pendingExportPlan.mode || "").toUpperCase()
                                    color: window.pendingExportPlan.mode === "Scene preset" ? window.accentPrimary : window.accentSecondary
                                    font.pixelSize: window.p(11); font.bold: true; Layout.fillWidth: true
                                }
                                Text { text: window.exportReviewCount(exportReviewAssetRows) + " / " + exportReviewAssetRows.count; color: "#E0E0E0"; font.pixelSize: window.p(10); font.bold: true }
                                Button {
                                    text: "ALL"
                                    onClicked: { window.setExportReviewAll(exportReviewAssetRows, true) }
                                    background: Rectangle { color: "#080808"; border.color: "#444444" }
                                    contentItem: Text {
                                        text: parent.text
                                        color: "#BBBBBB"
                                        font.pixelSize: window.p(8)
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                                Button {
                                    text: "NONE"
                                    onClicked: { window.setExportReviewAll(exportReviewAssetRows, false) }
                                    background: Rectangle { color: "#080808"; border.color: "#444444" }
                                    contentItem: Text {
                                        text: parent.text
                                        color: "#BBBBBB"
                                        font.pixelSize: window.p(8)
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                            }
                            Repeater {
                                model: exportReviewAssetRows
                                delegate: RowLayout {
                                    required property string assetId
                                    required property string title
                                    required property string assetType
                                    required property string collection
                                    required property string duration
                                    required property bool include
                                    Layout.fillWidth: true
                                    spacing: window.p(6)
                                    CheckBox {
                                        checked: include
                                        onToggled: exportReviewAssetRows.setProperty(index, "include", checked)
                                        indicator: Rectangle { implicitWidth: window.p(16); implicitHeight: window.p(16); radius: 0; color: parent.checked ? window.accentPrimary : "#050505"; border.color: parent.checked ? window.accentPrimary : "#666666"; Text { anchors.centerIn: parent; text: parent.parent.checked ? "✓" : ""; color: "#000000"; font.pixelSize: window.p(12); font.bold: true } }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 1
                                        Text { text: title; color: "#E8E8E8"; font.pixelSize: window.p(10); elide: Text.ElideRight; Layout.fillWidth: true }
                                        Text { text: (collection || assetType) + (duration ? " · " + duration : ""); color: "#777777"; font.pixelSize: window.p(8); elide: Text.ElideRight; Layout.fillWidth: true }
                                    }
                                }
                            }
                            Text {
                                visible: exportReviewAssetRows.count === 0
                                text: "No source assets were selected. Return to the library and select at least one background."
                                color: "#D98C48"; font.pixelSize: window.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true
                            }
                            Text {
                                visible: window.pendingExportPlan.mode === "Scene preset"
                                text: "Scene presets are applied as a lightweight TJA header; no video rendering is required."
                                color: "#777777"; font.pixelSize: window.p(8); wrapMode: Text.WordWrap; Layout.fillWidth: true
                            }
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Text { text: window.pendingExportPlan.mode === "Scene preset" ? "STEP 2: PREPARE SCENE FLAG  →  STEP 3: REVIEW / WRITE TJA" : "STEP 2: BUILD BACKGROUNDS  →  STEP 3: REVIEW / WRITE TJA"; color: "#777777"; font.pixelSize: window.p(8); Layout.fillWidth: true }
                Button {
                    text: "CANCEL"
                    onClicked: { pendingExportPlan = ({}); exportSelectionReviewDialog.close() }
                    background: Rectangle { color: "#000000"; border.color: "#555555" }
                    contentItem: Text { text: parent.text; color: "#CCCCCC"; font.pixelSize: window.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
                Button {
                    text: window.pendingExportPlan.mode === "Scene preset" ? "PREPARE SCENE ASSIGNMENT  →" : "BUILD BACKGROUNDS  →"
                    enabled: window.exportReviewCount(exportReviewSongRows) > 0 && window.exportReviewCount(exportReviewAssetRows) > 0
                    onClicked: window.buildReviewedExport()
                    background: Rectangle { color: parent.enabled ? window.accentPrimary : "#333333"; border.color: parent.enabled ? window.accentPrimary : "#444444" }
                    contentItem: Text { text: parent.text; color: parent.enabled ? "#000000" : "#888888"; font.pixelSize: window.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

    Dialog {
        id: exportProgressDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(560), window.width - window.p(48))
        title: "Building background assignment"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        background: Rectangle { radius: 0; color: "#050505"; border.width: 2; border.color: window.accentPrimary }
        contentItem: ColumnLayout {
            spacing: window.p(12)
            Text {
                text: window.exportCanCancel
                    ? (window.exportSourceMode === "Scene preset" ? "STEP 2 / 3 · PREPARING SCENE ASSIGNMENTS" : "STEP 2 / 3 · BUILDING BACKGROUNDS")
                    : "STEP 3 / 3 · WRITING ASSIGNMENTS TO TJA"
                color: window.accentPrimary; font.pixelSize: window.p(15); font.bold: true; Layout.fillWidth: true
            }
            Text { text: window.exportProgressText; color: "#E0E0E0"; font.pixelSize: window.p(12); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            ProgressBar {
                Layout.fillWidth: true
                from: 0
                to: Math.max(1, window.exportProgressTotal)
                value: window.exportProgressCurrent
                indeterminate: window.exportProgressTotal <= 0
            }
            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: window.exportProgressTotal > 0
                        ? window.exportProgressCurrent + " / " + window.exportProgressTotal + " songs / jobs"
                        : "No TJA is changed during background generation."
                    color: "#888888"
                    font.pixelSize: window.p(10)
                    Layout.fillWidth: true
                }
                Button {
                    visible: window.exportCanCancel
                    enabled: !window.exportCancelRequested
                    text: window.exportCancelRequested ? "CANCELLING…" : "CANCEL BUILD"
                    onClicked: {
                        window.exportCancelRequested = true
                        window.exportProgressText = "Cancellation requested · stopping the active FFmpeg render and retaining completed outputs…"
                        studio.cancelExportPreparation()
                    }
                    background: Rectangle { color: "#160806"; border.color: "#EF451A" }
                    contentItem: Text { text: parent.text; color: "#EF7053"; font.pixelSize: window.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

    Dialog {
        id: exportReviewDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(900), window.width - window.p(48))
        height: Math.min(window.p(760), window.height - window.p(48))
        title: "Review background assignments"
        standardButtons: Dialog.NoButton
        background: Rectangle { radius: 0; color: "#050505"; border.width: 2; border.color: window.accentPrimary }
        contentItem: ColumnLayout {
            spacing: window.p(10)
            RowLayout {
                Layout.fillWidth: true
                Text { text: "TJA CHANGE REVIEW"; color: window.accentPrimary; font.pixelSize: window.p(16); font.bold: true; Layout.fillWidth: true }
                Text { text: window.exportReviewChangedCount + " chart(s) to change"; color: "#E0E0E0"; font.pixelSize: window.p(11); font.bold: true }
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                ScrollBar.vertical.policy: ScrollBar.AsNeeded
                TextArea {
                    text: window.exportReviewText
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextArea.Wrap
                    color: "#D0D0D0"
                    selectionColor: window.accentSecondary
                    font.family: "Consolas"
                    font.pixelSize: window.p(10)
                    background: Rectangle { color: "#000000"; border.width: 1; border.color: "#333333" }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: "Cancel keeps generated media in the library but leaves every TJA unchanged."
                    color: "#888888"
                    font.pixelSize: window.p(9)
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
                Button {
                    text: "CANCEL"
                    onClicked: {
                        studio.discardPreparedExport(window.preparedExportToken)
                        window.preparedExportToken = ""
                        exportReviewDialog.close()
                    }
                    background: Rectangle { color: "#000000"; border.color: "#555555" }
                    contentItem: Text { text: parent.text; color: "#CCCCCC"; font.pixelSize: window.p(11); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
                Button {
                    text: "WRITE " + window.exportReviewChangedCount + " TJA CHANGES"
                    enabled: window.exportReviewChangedCount > 0 && window.preparedExportToken.length > 0
                    onClicked: window.applyReviewedExport()
                    background: Rectangle { color: parent.enabled ? window.accentPrimary : "#333333"; border.color: parent.enabled ? window.accentPrimary : "#444444" }
                    contentItem: Text { text: parent.text; color: parent.enabled ? "#000000" : "#888888"; font.pixelSize: window.p(11); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

    Dialog {
        id: noticeDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(520), window.width - window.p(48))
        title: window.noticeTitle
        standardButtons: Dialog.Ok
        background: Rectangle { radius: 0; color: "#080808"; border.color: "#4F8C37" }
        contentItem: ColumnLayout {
            spacing: window.p(12)
            Text { text: window.noticeTitle; color: "#EEEEEE"; font.pixelSize: window.p(16); font.bold: true; Layout.fillWidth: true; wrapMode: Text.WordWrap }
            Text { text: window.noticeBody; color: "#A9B6C1"; font.pixelSize: window.p(11); Layout.fillWidth: true; wrapMode: Text.WordWrap }
        }
    }
    Dialog {
        id: songTagDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(540), window.width - window.p(48))
        title: "Edit song tags"
        standardButtons: Dialog.NoButton
        onOpened: songTagsField.text = window.songTagsCsv
        background: Rectangle { radius: 0; color: "#050505"; border.color: window.accentSecondary; border.width: 2 }
        contentItem: ColumnLayout {
            spacing: window.p(12)
            Text { text: "TAG SELECTED SONGS / AUDIO"; color: "#FFFFFF"; font.pixelSize: window.p(16); font.bold: true }
            Text {
                text: window.songTagTargetIds.length + " song/audio item(s) selected · tags are stored locally against the song and its linked audio. Original audio and TJA files are never modified."
                color: "#A9B6C1"; font.pixelSize: window.p(11); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            Text { text: "Tags · comma separated"; color: "#DEDEDE"; font.pixelSize: window.p(12); font.bold: true }
            TextField {
                id: songTagsField
                Layout.fillWidth: true
                Layout.preferredHeight: window.p(46)
                text: window.songTagsCsv
                placeholderText: "punk, dark, synthwave, vocaloid"
                onTextEdited: window.songTagsCsv = text
                color: "#FFFFFF"
                font.pixelSize: window.p(13)
                background: Rectangle { radius: 0; color: "#000000"; border.color: songTagsField.activeFocus ? window.accentPrimary : "#333333" }
            }
            Flow {
                Layout.fillWidth: true
                spacing: window.p(6)
                Repeater {
                    model: window.recentTags.slice(0, 8)
                    delegate: Button {
                        required property string modelData
                        text: modelData
                        onClicked: {
                            window.songTagsCsv = window.addTagToSearch(window.songTagsCsv, modelData)
                            songTagsField.text = window.songTagsCsv
                        }
                        background: Rectangle { radius: 0; color: "#090909"; border.color: window.accentSecondary }
                        contentItem: Text { text: parent.text; color: window.accentSecondary; font.pixelSize: window.p(10); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }
            }
            ComboBox {
                Layout.fillWidth: true
                model: ["Add tags", "Replace tags", "Remove tags"]
                currentIndex: Math.max(0, find(window.songTagMode))
                onActivated: window.songTagMode = currentText
                palette.text: "#E0E0E0"
                background: Rectangle { radius: 0; color: "#0B0B0B"; border.color: "#333333" }
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "Cancel"; onClicked: songTagDialog.close() }
                Button {
                    text: "Save song tags"
                    onClicked: window.saveSongTags()
                    background: Rectangle { radius: 0; color: window.accentPrimary }
                    contentItem: Text { text: parent.text; color: "#000000"; font.pixelSize: window.p(11); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

    Dialog {
        id: songMetadataDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(600), window.width - window.p(48))
        title: "Edit song metadata"
        standardButtons: Dialog.NoButton
        onOpened: {
            songMetadataTitleField.text = window.songMetadataTitle
            songMetadataArtistField.text = window.songMetadataArtist
            songMetadataGenreField.text = window.songMetadataGenre
        }
        background: Rectangle { radius: 0; color: "#050505"; border.width: 2; border.color: window.accentPrimary }
        contentItem: ColumnLayout {
            spacing: window.p(12)
            Text { text: "EDIT SONG METADATA"; color: "#EEEEEE"; font.pixelSize: window.p(16); font.bold: true }
            Text { text: "Changes are written directly to every TJA chart file in this song folder. Each changed file receives one numbered .bak backup; encoding and chart data are preserved."; color: "#A0A0A0"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            Text { text: "Song title"; color: "#DADADA"; font.pixelSize: window.p(11); font.bold: true }
            TextField {
                id: songMetadataTitleField
                Layout.fillWidth: true
                text: window.songMetadataTitle
                onTextEdited: window.songMetadataTitle = text
                color: "#FFFFFF"
                font.pixelSize: window.p(12)
                background: Rectangle { radius: 0; color: "#000000"; border.color: songMetadataTitleField.activeFocus ? window.accentPrimary : "#333333" }
            }
            Text { text: "Artist / first subtitle credit"; color: "#DADADA"; font.pixelSize: window.p(11); font.bold: true }
            TextField {
                id: songMetadataArtistField
                Layout.fillWidth: true
                text: window.songMetadataArtist
                onTextEdited: window.songMetadataArtist = text
                color: "#FFFFFF"
                font.pixelSize: window.p(12)
                background: Rectangle { radius: 0; color: "#000000"; border.color: songMetadataArtistField.activeFocus ? window.accentSecondary : "#333333" }
            }
            Text { text: "Genre (declared TJA GENRE; blank removes it)"; color: "#DADADA"; font.pixelSize: window.p(11); font.bold: true }
            TextField {
                id: songMetadataGenreField
                Layout.fillWidth: true
                text: window.songMetadataGenre
                onTextEdited: window.songMetadataGenre = text
                color: "#FFFFFF"
                font.pixelSize: window.p(12)
                background: Rectangle { radius: 0; color: "#000000"; border.color: songMetadataGenreField.activeFocus ? window.accentSecondary : "#333333" }
            }
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: "#333333" }
            Text {
                text: "CURRENT BACKGROUND ASSIGNMENTS"
                color: "#FCE92B"
                font.pixelSize: window.p(10)
                font.bold: true
                font.letterSpacing: 0.6
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: window.p(8)
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: window.p(2)
                    Text { text: "SCENE"; color: "#A0A0A0"; font.pixelSize: window.p(9); font.bold: true }
                    Text {
                        Layout.fillWidth: true
                        text: window.findSong(window.songMetadataTargetId)
                            ? (window.findSong(window.songMetadataTargetId).sceneAssignmentLabel || "—") : "—"
                        color: "#FCE92B"
                        font.pixelSize: window.p(10)
                        elide: Text.ElideRight
                    }
                }
                Button {
                    text: "CLEAR SCENE"
                    enabled: window.hasSongAssignment(window.songMetadataTargetId, "SCENEPRESET")
                    onClicked: window.requestClearSongAssignment(window.songMetadataTargetId, "SCENEPRESET")
                    Layout.preferredHeight: window.p(29)
                    background: Rectangle { radius: 0; color: "#080808"; border.width: 1; border.color: parent.enabled ? "#9A3D2F" : "#303030" }
                    contentItem: Text { text: parent.text; color: parent.enabled ? "#EF725F" : "#555555"; font.pixelSize: window.p(8); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: window.p(8)
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: window.p(2)
                    Text { text: "BACKGROUND VIDEO"; color: "#A0A0A0"; font.pixelSize: window.p(9); font.bold: true }
                    Text {
                        Layout.fillWidth: true
                        text: window.findSong(window.songMetadataTargetId)
                            ? (window.findSong(window.songMetadataTargetId).videoAssignmentLabel || "—") : "—"
                        color: "#FCE92B"
                        font.pixelSize: window.p(10)
                        elide: Text.ElideRight
                    }
                }
                Button {
                    text: "CLEAR BG"
                    enabled: window.hasSongAssignment(window.songMetadataTargetId, "BGMOVIE")
                    onClicked: window.requestClearSongAssignment(window.songMetadataTargetId, "BGMOVIE")
                    Layout.preferredHeight: window.p(29)
                    background: Rectangle { radius: 0; color: "#080808"; border.width: 1; border.color: parent.enabled ? "#9A3D2F" : "#303030" }
                    contentItem: Text { text: parent.text; color: parent.enabled ? "#EF725F" : "#555555"; font.pixelSize: window.p(8); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
            Text {
                text: "Clearing removes only this song's TJA assignment headers. The scene and video assets remain in the library; changed TJA files receive numbered .bak backups."
                color: "#888888"
                font.pixelSize: window.p(9)
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "CANCEL"; onClicked: songMetadataDialog.close() }
                Button {
                    text: "SAVE METADATA"
                    onClicked: window.saveSongMetadata()
                    background: Rectangle { radius: 0; color: window.accentPrimary }
                    contentItem: Text { text: parent.text; color: "#000000"; font.pixelSize: window.p(11); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

    Dialog {
        id: clearSongAssignmentDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(520), window.width - window.p(48))
        title: assignmentRemovalHeader === "SCENEPRESET" ? "Remove scene assignment" : "Remove background-video assignment"
        standardButtons: Dialog.NoButton
        background: Rectangle { radius: 0; color: "#050505"; border.width: 2; border.color: window.accentSecondary }
        contentItem: ColumnLayout {
            spacing: window.p(12)
            Text {
                Layout.fillWidth: true
                text: "This removes " + assignmentRemovalHeader + " from every TJA chart file in "
                    + (assignmentRemovalSongIds.length === 1 && window.findSong(assignmentRemovalSongIds[0])
                        ? window.findSong(assignmentRemovalSongIds[0]).title : "this song")
                    + "'s song folder. Only this one song is affected."
                color: "#E0E0E0"
                font.pixelSize: window.p(11)
                wrapMode: Text.WordWrap
            }
            Text {
                Layout.fillWidth: true
                text: "A numbered .bak backup is created for every changed TJA file. The scene presets and video assets themselves are not deleted."
                color: "#A0A0A0"
                font.pixelSize: window.p(10)
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "CANCEL"; onClicked: clearSongAssignmentDialog.close() }
                Button {
                    text: assignmentRemovalHeader === "SCENEPRESET" ? "REMOVE SCENE" : "REMOVE BG VIDEO"
                    onClicked: window.confirmClearSongAssignment()
                    background: Rectangle { radius: 0; color: "#EF451A" }
                    contentItem: Text { text: parent.text; color: "#FFFFFF"; font.pixelSize: window.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

    Dialog {
        id: metadataDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(560), window.width - window.p(48))
        title: "Edit video names and tags"
        standardButtons: Dialog.NoButton
        onOpened: {
            metadataNameField.text = window.metadataName
            metadataTagsField.text = window.metadataTags
        }
        background: Rectangle { radius: 0; color: "#080808"; border.color: "#4F8C37" }
        contentItem: ColumnLayout {
            spacing: window.p(12)
            Text { text: "EDIT SELECTED ASSETS"; color: "#EEEEEE"; font.pixelSize: window.p(15); font.bold: true }
            Text {
                text: window.metadataRenameFiles
                    ? (window.metadataTargetIds.length === 1
                        ? "Rename the actual video file and synchronize its in-app name. The extension and collection stay the same."
                        : "Rename and consolidate the selected videos into a new collection. Files receive sequential names in natural source order.")
                    : (window.metadataTargetIds.length === 1
                        ? "Change the app-only display name and tags. The source filename will not change."
                        : window.metadataTargetIds.length + " assets selected · display name is available only for a single asset unless file renaming is enabled.")
                color: "#A9B6C1"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            CheckBox {
                visible: window.currentAssetTab === "Visualizers" || window.currentAssetTab === "Chops"
                checked: window.metadataRenameFiles
                text: window.metadataTargetIds.length > 1
                    ? "Rename files and consolidate into a new collection"
                    : "Rename source file and synchronize its in-app name"
                onToggled: window.metadataRenameFiles = checked
                palette.text: "#E0E0E0"
                font.pixelSize: window.p(10)
            }
            Text {
                text: window.metadataRenameFiles
                    ? (window.metadataTargetIds.length > 1 ? "New collection name / filename prefix" : "New filename (extension preserved)")
                    : "Display name (app only)"
                color: "#DEDEDE"; font.pixelSize: window.p(10); font.bold: true
            }
            TextField {
                id: metadataNameField
                Layout.fillWidth: true
                enabled: window.metadataTargetIds.length === 1 || window.metadataRenameFiles
                text: window.metadataName
                placeholderText: window.metadataRenameFiles
                    ? (window.metadataTargetIds.length > 1 ? "Example: Weird Aesthetics" : "Example: Industrial_Glitch")
                    : "Friendly name (leave blank to use filename)"
                onTextEdited: window.metadataName = text
                color: "#E8E8E8"
                background: Rectangle { radius: 0; color: "#040404"; border.color: metadataNameField.activeFocus ? "#FCE92B" : "#292929" }
            }
            Text { text: "Tags · comma separated"; color: "#DEDEDE"; font.pixelSize: window.p(10); font.bold: true }
            TextField {
                id: metadataTagsField
                Layout.fillWidth: true
                text: window.metadataTags
                placeholderText: "dark, punk, industrial, glitch"
                onTextEdited: window.metadataTags = text
                color: "#E8E8E8"
                background: Rectangle { radius: 0; color: "#040404"; border.color: metadataTagsField.activeFocus ? "#FCE92B" : "#292929" }
            }
            Flow {
                Layout.fillWidth: true
                spacing: window.p(6)
                Repeater {
                    model: window.recentTags.slice(0, 8)
                    delegate: Button {
                        required property string modelData
                        text: modelData
                        onClicked: {
                            window.metadataTags = window.addTagToSearch(window.metadataTags, modelData)
                            metadataTagsField.text = window.metadataTags
                        }
                        background: Rectangle { radius: 0; color: "#090909"; border.color: window.accentSecondary }
                        contentItem: Text { text: parent.text; color: window.accentSecondary; font.pixelSize: window.p(10); leftPadding: window.p(7); rightPadding: window.p(7); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    }
                }
            }
            ComboBox {
                Layout.fillWidth: true
                model: ["Add tags", "Replace tags", "Remove tags"]
                currentIndex: Math.max(0, find(window.metadataTagMode))
                onActivated: window.metadataTagMode = currentText
                palette.text: "#E0E0E0"
                background: Rectangle { radius: 0; color: "#0B0B0B"; border.color: "#2B2B2B" }
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "Cancel"; onClicked: metadataDialog.close() }
                Button {
                    text: window.metadataRenameFiles ? "REVIEW RENAME" : "Save metadata"
                    onClicked: window.saveAssetMetadata()
                    background: Rectangle { radius: 0; color: "#FCE92B" }
                    contentItem: Text { text: parent.text; color: "#000000"; font.pixelSize: window.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

    Dialog {
        id: assetRenameReviewDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(680), window.width - window.p(48))
        height: Math.min(window.p(620), window.height - window.p(48))
        title: "Review video asset rename"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        background: Rectangle { radius: 0; color: "#080808"; border.color: "#40A7FF"; border.width: 1 }
        contentItem: ColumnLayout {
            spacing: window.p(11)
            Text { text: "RENAME REVIEW / NO FILES CHANGED YET"; color: "#40A7FF"; font.pixelSize: window.p(14); font.bold: true }
            Text {
                text: (window.metadataRenamePreview.sourceCount || 0) + " asset(s) · "
                    + (window.metadataRenamePreview.category || "Video Library")
                    + (window.metadataRenamePreview.destinationCollection
                        ? " → " + window.metadataRenamePreview.destinationCollection : " · existing collection retained")
                color: "#E0E0E0"; font.pixelSize: window.p(11); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            Text {
                text: window.metadataRenamePreview.isBulk
                    ? "All selected files will be moved into one new collection and numbered from 001. Existing files will not be overwritten."
                    : "The selected file will be renamed in its current collection. Its original extension is retained."
                color: "#9AA7B2"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                color: "#030303"
                border.color: "#292929"
                ScrollView {
                    anchors.fill: parent
                    anchors.margins: window.p(8)
                    clip: true
                    ColumnLayout {
                        width: parent.width
                        spacing: window.p(5)
                        Repeater {
                            model: (window.metadataRenamePreview.entries || []).slice(0, 80)
                            delegate: ColumnLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: window.p(2)
                                Text { text: modelData.oldPath; color: "#898989"; font.pixelSize: window.p(8); wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                                Text { text: "→  " + modelData.newPath; color: "#DCE8F0"; font.pixelSize: window.p(9); wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                                Rectangle { Layout.fillWidth: true; height: 1; color: "#202020" }
                            }
                        }
                        Text {
                            visible: (window.metadataRenamePreview.entries || []).length > 80
                            text: "… plus " + ((window.metadataRenamePreview.entries || []).length - 80) + " more file(s)"
                            color: "#888888"; font.pixelSize: window.p(9)
                        }
                    }
                }
            }
            Text {
                text: "Existing thumbnails, tags and cached technical metadata will be retained. Matching path references in manifests, favorites and identifiable TJA BGMOVIE assignments will be updated. Ambiguous bare filenames will be reported rather than guessed."
                color: "#8CFF60"; font.pixelSize: window.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "BACK"; onClicked: assetRenameReviewDialog.close() }
                Button {
                    text: "CONFIRM RENAME"
                    onClicked: window.confirmVideoAssetRename()
                    background: Rectangle { radius: 0; color: "#40A7FF"; border.color: "#40A7FF" }
                    contentItem: Text { text: parent.text; color: "#000000"; font.pixelSize: window.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

}
