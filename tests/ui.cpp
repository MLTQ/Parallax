#include "backend.h"
#include "theme.h"
#include "translator.h"
#include <QtTest>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QQuickItem>
#include <QQmlApplicationEngine>
#include <QQmlContext>

static QQuickItem *findVisualItem(QQuickItem *root, const QString &name) {
    if (root->objectName() == name) return root;
    for (auto *child : root->childItems())
        if (auto *found = findVisualItem(child, name)) return found;
    return nullptr;
}

class UiTests : public QObject {
    Q_OBJECT
private slots:
    void monitorAndImport() {
        QTemporaryDir scratch;
        QVERIFY(scratch.isValid());
        QFile lang(scratch.filePath("language"));
        QVERIFY(lang.open(QIODevice::WriteOnly));
        lang.write("en");
        lang.close();
        Theme theme(scratch.path());
        Translator translator(lang.fileName());
        QCoreApplication::installTranslator(&translator);
        Backend backend;
        QQmlApplicationEngine engine;
        connect(&translator, &Translator::changed, &engine, &QQmlEngine::retranslate);
        engine.rootContext()->setContextProperty("theme", &theme);
        engine.rootContext()->setContextProperty("translator", &translator);
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.load(QUrl("qrc:/Main.qml"));
        QVERIFY(!engine.rootObjects().isEmpty());
        auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().first());
        QVERIFY(QTest::qWaitForWindowExposed(window));
        QTest::qWait(250);
        auto capture = [&](QString name) {
            if (qEnvironmentVariableIsSet("PARALLAX_TEST_IMAGES")) {
                const auto file = QDir(qEnvironmentVariable("PARALLAX_TEST_IMAGES")).filePath(name + ".png");
                QVERIFY(window->grabWindow().save(file));
            }
        };
        capture("studio");
        auto *upscale = findVisualItem(window->contentItem(), "upscale2x");
        auto *size = findVisualItem(window->contentItem(), "outputSize");
        QVERIFY(upscale && size);
        QCOMPARE(size->property("text").toString(), QString("1920 × 408"));
        QTest::mouseClick(window, Qt::LeftButton, Qt::NoModifier,
                          upscale->mapToScene(upscale->boundingRect().center()).toPoint());
        QVERIFY(backend.upscale());
        QCOMPARE(size->property("text").toString(), QString("3840 × 816"));
        window->setProperty("half", true);
        QCOMPARE(size->property("text").toString(), QString("1920 × 816"));
        window->setProperty("half", false);
        auto *item = findVisualItem(window->contentItem(), "depthTab");
        QVERIFY(item);
        QPointF center = item->mapToScene(item->boundingRect().center());
        QTest::mouseClick(window, Qt::LeftButton, Qt::NoModifier, center.toPoint());
        QCOMPARE(window->property("mode").toInt(), 1);
        QVERIFY(lang.open(QIODevice::WriteOnly | QIODevice::Truncate));
        lang.write("da");
        lang.close();
        QTRY_COMPARE(translator.language(), QString("da"));
        QTest::qWait(150);
        capture("danish-depth");
        backend.load(QUrl::fromLocalFile(scratch.filePath("missing.mp4")));
        QTRY_VERIFY_WITH_TIMEOUT(!backend.state()["issue"].toString().isEmpty(), 5000);
        QCOMPARE(backend.state()["file"], QString("Sintel.mp4"));
        QCOMPARE(backend.state()["action"], QString());
        QCoreApplication::removeTranslator(&translator);
    }
};
QTEST_MAIN(UiTests)
#include "ui.moc"
