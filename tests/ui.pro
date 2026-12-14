QT += core gui qml quick quickcontrols2 dbus testlib
CONFIG += c++17 testcase
TARGET = ui_tests
DESTDIR = ..
INCLUDEPATH += ../src
SOURCES += ui.cpp ../src/backend.cpp ../src/theme.cpp ../src/translator.cpp ../src/portalfilepicker.cpp
HEADERS += ../src/backend.h ../src/theme.h ../src/translator.h ../src/filepicker.h ../src/portalfilepicker.h
RESOURCES += ../src/resources.qrc
