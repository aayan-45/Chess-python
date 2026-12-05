[app]
title = Python Chess
package.name = pychess
package.domain = org.myapps
source.dir = .
source.include_exts = py,png
version = 1.0
requirements = python3,pygame,chess
orientation = portrait
fullscreen = 1
icon.filename = %(source.dir)s/icon.png

[buildozer]
log_level = 2
warn_on_root = 1

# Android
android.api = 33
android.minapi = 21
android.archs = arm64-v8a
android.accept_sdk_license = True
