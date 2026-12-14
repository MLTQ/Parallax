#include "backend.h"
#include "theme.h"
#include "translator.h"
#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickStyle>
#include <QFileInfo>
#include <QIcon>
#include <unistd.h>
#include <cstdio>

int main(int argc, char **argv) {
    const QString action = argc > 1 ? QString::fromLocal8Bit(argv[1]) : QString();
    if (QStringList{"inspect", "preview", "export", "--help", "-h"}.contains(action)) {
        QCoreApplication app(argc, argv);
        if (action == "--help" || action == "-h") {
            puts("parallax open [VIDEO]\nparallax inspect VIDEO [--json]\nparallax preview VIDEO NEW_FOLDER [--time SEC] [--strength 0..4] [--upscale 1|2]\nparallax export VIDEO NEW.mp4 [--layout full|half] [--upscale 1|2] [--strength 0..4] [--device auto|cpu|cuda:N]");
            return 0;
        }
        QList<QByteArray> args{Backend::python().toLocal8Bit(), Backend::worker().toLocal8Bit()};
        for (int i = 1; i < argc; ++i) args << argv[i];
        if (!app.arguments().contains("--model")) args << "--model" << Backend::model().toLocal8Bit();
        QList<char *> raw;
        for (auto &arg : args) raw << arg.data();
        raw << nullptr;
        execvp(raw[0], raw.data());
        perror("Could not start Python");
        return 1;
    }
    QGuiApplication app(argc, argv);
    app.setApplicationName("parallax");
    app.setDesktopFileName("parallax");
    app.setWindowIcon(QIcon(":/parallax.svg"));
    QQuickStyle::setStyle("Material");
    Translator translator;
    app.installTranslator(&translator);
    Theme theme;
    Backend backend;
    QQmlApplicationEngine engine;
    QObject::connect(&translator, &Translator::changed, &engine, &QQmlEngine::retranslate);
    engine.rootContext()->setContextProperty("translator", &translator);
    engine.rootContext()->setContextProperty("theme", &theme);
    engine.rootContext()->setContextProperty("backend", &backend);
    engine.load(QUrl("qrc:/Main.qml"));
    if (engine.rootObjects().isEmpty()) return 1;
    const auto args = app.arguments();
    const int input = action == "open" ? 2 : 1;
    if (args.size() > input) backend.load(QUrl::fromLocalFile(QFileInfo(args[input]).absoluteFilePath()));
    return app.exec();
}
