[app]
title = Image Viewer App
package.name = imageviewerapp
package.domain = com.imageviewer.app
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,txt,db
version = 0.1.0
requirements = python3,kivy,pillow,pyjnius,openssl
orientation = portrait
fullscreen = 0
android.permissions = INTERNET,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES
android.api = 34
android.minapi = 21
android.ndk = 25b
android.accept_sdk_license = True
android.archs = arm64-v8a

[buildozer]
log_level = 2
warn_on_root = 0
