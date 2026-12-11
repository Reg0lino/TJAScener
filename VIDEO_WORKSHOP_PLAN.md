# TJAScener - Video Workshop
## Personal Development Specification

### 1. PROJECT GOAL

Add a video library and background video management system to TJAScener.

The system will manage source footage, generate reusable video clips, assemble song-length background reels, and assign videos to YataiDON charts.

This is a personal-use application. There is no need to implement multi-user functionality, cloud services, user accounts, or distribution packaging.

Python will manage the interface and file operations. FFmpeg will handle video processing.

---

### 2. CORE DESIGN PRINCIPLES

- Keep the original downloaded videos intact.
- Keep the video library outside the YataiDON Songs directory.
- Avoid unnecessary duplication of video files.
- Allow multiple songs to reference the same video.
- Make all generated assets traceable to their original source.
- Keep individual source clips separate from finished song-length reels.
- Never automatically mix visually unrelated collections.
- Make all video processing repeatable.
- Preserve existing TJAScener TJA editing functionality.

### 3. VIDEO LIBRARY STRUCTURE

Proposed structure:

VideoLibrary/
|
|-- Retro_80s/
|   |-- 80s_Retro_Sunscapes/
|
|-- Electronic_Abstract/
|   |-- Abstract_Geometry_Vol_1/
|   |-- Beeple_Four_Color_Process/
|
|-- Experimental_Abstract/
|   |-- Beeple_Resolume_Pack/
|
|-- Experimental_Psychedelic/
|   |-- Beeple_Brainfeeder_VJ_Clips/
|
|-- Beeple_Manifest_Destiny/
|   |-- Original collection kept together
|
|-- Punk_Hardcore/
|   |-- _Source_Videos/
|   |-- _Chunks_2min/
|   |-- _Thumbnails/
|
|-- Generated_Reels/
|
|-- Metadata/
    |-- video_library.db

Manifest Destiny must remain a standalone collection. It must not automatically be combined with other Beeple or abstract collections. It may be deliberately selected for a punk or hardcore project.

---

### 4. VIDEO LIBRARY MANAGER

The application should scan the VideoLibrary directory recursively.

For every video, track:

- Filename
- Full path
- Collection
- Duration
- Resolution
- Frame rate
- File size
- Codec
- Thumbnail location
- Tags
- Source/original filename
- Whether it is an original or generated asset

Allow the user to:

- Browse collections
- Preview videos
- View thumbnails
- Assign tags
- Rate clips
- Mark clips as excluded
- Search by filename or tag
- Identify duplicate files

Tags should support multiple categories.

Example:

Clip: Rainy_Neon_Street.mp4

Collection: EDM

Tags:
- Rain
- Night
- Urban
- Neon
- Atmospheric
- Blue
- Slow_Motion

A clip should be allowed to belong to multiple mood searches without physically duplicating it.

---

### 5. LONG VIDEO IMPORT AND SEGMENTATION

Provide an import function for long-form videos.

Requirements:

- Select one or multiple source videos.
- Specify chunk duration.
- Default chunk duration: 120 seconds.
- Preserve original files.
- Automatically number output clips.
- Generate thumbnails.
- Record source timestamps.
- Record output metadata.
- Support batch processing.

Initial encoding profile:

Container: MP4
Video codec: H.264
Resolution: 640x360
Frame rate: 30 FPS
Quality: CRF 25
Audio: None
Pixel format: yuv420p

FFmpeg performs all encoding.

The source video must never be overwritten.

---

### 6. MOOD AND VISUAL PROFILES

Music genres alone are insufficient for selecting video footage.

Use visual mood profiles.

Initial profiles:

PUNK_HARDCORE
- Aggressive
- Gritty
- Industrial
- Dark
- Documentary
- Live_Performance

LIQUID_DNB
- Atmospheric
- Rain
- Flowing
- Night
- Blue
- Urban

NEUROFUNK
- Industrial
- Mechanical
- Futuristic
- Dark
- High_Contrast

JUNGLE
- Retro
- VHS
- Urban
- Rave
- Nostalgic

SYNTHWAVE
- Neon
- Retro
- Sunset
- Futuristic
- Purple
- Night

EDM
- Abstract
- Geometric
- Colorful
- High_Energy
- Futuristic

AMBIENT
- Nature
- Clouds
- Water
- Fog
- Slow_Motion
- Minimal

Profiles should be editable rather than hardcoded.

Collections must remain independent. Mood tags can make an individual clip discoverable in other contexts, but the application must not automatically combine entire collections.

---

### 7. REEL GENERATOR

The Reel Generator assembles multiple source clips into a longer video.

Features:

- Select clips manually or through mood profiles.
- Specify target duration.
- Randomized clip selection.
- Avoid immediate repeats.
- Avoid excessive repetition.
- Adjustable clip duration.
- Optional crossfades.
- Optional randomized ordering.
- Preview the selected sequence.
- Regenerate the sequence.
- Save generated reels centrally.

A generated reel should have a record of every source clip used and its position in the final video.

Do not generate a unique video for every song unless explicitly requested.

One generated reel should be reusable by multiple songs.

---

### 8. YATAIDON SONG MANAGER

Scan the configured YataiDON Songs directory.

Read TJA files and inspect their BGMOVIE headers.

Classify each song:

ASSIGNED
A BGMOVIE header exists and its referenced video is valid.

UNASSIGNED
No BGMOVIE header exists.

MISSING
A BGMOVIE header exists but its referenced file cannot be found.

UNUSED
A generated video is not currently referenced by any chart.

The application must be able to:

- Browse songs.
- See which songs have videos.
- Assign an existing video.
- Assign one video to multiple songs.
- Remove video assignments.
- Detect missing video references.
- Scan for assignment changes made outside TJAScener.

The TJA file is the source of truth for assignments. The database should be reconciled against the actual headers during every scan.

Video paths should be written relative to each TJA file's location where possible.

YataiDON references videos using the BGMOVIE header.

Example:

BGMOVIE:..\..\VideoLibrary\Generated_Reels\DnB_Liquid_A.mp4

The final path must be verified against the actual song directory structure.

---

### 9. DATABASE AND METADATA

Use SQLite for the video library index, clip metadata, generated reel records, and assignment history.

The database should not replace the TJA file as the authoritative record of the current video assignment.

Suggested records:

VIDEO_ASSETS
- Asset ID
- Filename
- File path
- Duration
- Resolution
- Frame rate
- Size
- Asset type
- Collection ID

COLLECTIONS
- Collection ID
- Collection name
- Description
- Source information

TAGS
- Tag ID
- Tag name

ASSET_TAGS
- Asset ID
- Tag ID

GENERATED_REELS
- Reel ID
- Filename
- Duration
- Encoding profile
- Creation date

REEL_CONTENTS
- Reel ID
- Source Asset ID
- Source start time
- Source end time
- Sequence position

The database should be rebuildable by rescanning the library.

---

### 10. DEVELOPMENT ORDER

PHASE 1 - Library Management
- Recursive video scan
- Metadata extraction through FFprobe
- Collection browser
- Thumbnail generation
- Video preview
- Tag management

PHASE 2 - Long Video Processing
- Batch import
- Automatic segmentation
- Numbered clip generation
- Processing history
- Source-to-output tracking

PHASE 3 - Song Assignment
- Scan YataiDON Songs
- Parse BGMOVIE headers
- Identify assigned/unassigned/missing videos
- Assign existing videos to songs
- Update TJA headers safely

PHASE 4 - Reel Generator
- Manual clip selection
- Mood-based selection
- Randomized sequencing
- Transitions
- Long-form rendering
- Reel metadata

PHASE 5 - Application Integration
- Add Video Workshop to the existing TJAScener interface
- Keep video functionality isolated from existing TJA editing logic
- Add configuration for library and Songs paths
- Add rescan and validation functions

---

### 11. CURRENT STATUS

Existing application:
- TJAScener Python application
- TJA editing functionality already exists.

Video library:
- 115 videos inventoried in the initial scan.
- Retro 80s collection downloaded.
- Abstract Geometry collection downloaded.
- Multiple Beeple collections downloaded.
- Manifest Destiny collection kept separate.
- Two long punk/hardcore source videos identified.

Punk source videos:
- FreePunkLong1.mp4
- FreePunkLong2.mp4

Processing:
- FFmpeg 9.1 installed.
- FFprobe 9.1 installed.
- Two-minute segmentation script prepared.
- Expected output: 77 clips.
- Conversion settings: 640x360, 30 FPS, H.264, no audio.
- Original source videos preserved.

NEXT STEPS:
1. Complete the punk video segmentation.
2. Generate thumbnails and inspect representative clips.
3. Establish the final library taxonomy.
4. Build the Video Library scanner in Python.
5. Build the YataiDON song assignment scanner.
6. Integrate the Video Workshop into TJAScener.