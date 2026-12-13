# Sample-video assets — retained for development

The current Live View uses discovered local cameras and requires camera selection.
It does not offer a sample-video selection control. Adding an MP4 here alone will
not change the active source, and Start Camera does not automatically open it.

The modular video_source.py reader still supports file paths and automatic rewind
for future explicit source configuration. The obsolete, unused app VIDEO_PATH
setting was removed during the baseline audit. No video assets were renamed or deleted.
Paths are case-sensitive on some systems: Sample.mp4 and sample.mp4 may differ.
Do not treat historical Step 3 instructions as the current camera setup.
