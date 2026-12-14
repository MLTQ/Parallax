QT += core gui qml quick quickcontrols2 dbus
CONFIG += c++17
TARGET = parallax
SOURCES += src/main.cpp src/backend.cpp src/theme.cpp src/translator.cpp src/portalfilepicker.cpp
HEADERS += src/backend.h src/theme.h src/translator.h src/portalfilepicker.h src/filepicker.h
RESOURCES += src/resources.qrc
