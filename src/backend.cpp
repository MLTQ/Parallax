#include "backend.h"
#include <QCoreApplication>
#include <QDesktopServices>
#include <QDir>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QStandardPaths>
#include <QUuid>

QString Backend::dataDir() {
    const auto executable = QFileInfo(QCoreApplication::applicationFilePath()).canonicalFilePath();
    const auto checkout = QFileInfo(executable).absolutePath() + "/..";
    return QFileInfo::exists(checkout + "/src/engine.py") ? QDir(checkout).absolutePath()
                                                         : QStringLiteral("/usr/share/parallax");
}
QString Backend::worker() { return dataDir() + "/src/engine.py"; }
QString Backend::model() {
    const auto base = dataDir();
    return qEnvironmentVariable("PARALLAX_MODEL", QFileInfo::exists(base + "/build/model/model.safetensors")
                                ? base + "/build/model" : base + "/model");
}
QString Backend::python() {
    const QString override = qEnvironmentVariable("PARALLAX_PYTHON");
    if (!override.isEmpty()) return override;
    const QStringList candidates = {dataDir() + "/.venv/bin/python",
        QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + "/parallax/venv/bin/python"};
    for (const auto &path : candidates)
        if (QFileInfo(path).isExecutable()) return path;
    return QStringLiteral("python3");
}

Backend::Backend(QObject *parent) : QObject(parent) {
    connect(&m_picker, &FilePicker::openSelected, this, &Backend::load);
    connect(&m_picker, &FilePicker::failed, this, &Backend::fail);
    connect(&m_picker, &FilePicker::exportSelected, this, [this](const QUrl &url) {
        if (busy() || !url.isLocalFile()) return;
        m_output = url.toLocalFile();
        if (QFileInfo(m_output).suffix().isEmpty()) m_output += ".mp4";
        run("export", {m_source, m_output, "--strength", QString::number(m_strength),
                       "--layout", m_half ? "half" : "full", "--upscale", m_exportUpscale ? "2" : "1"});
    });
    connect(&m_job, &QProcess::readyReadStandardOutput, this, &Backend::readEvents);
    connect(&m_job, &QProcess::readyReadStandardError, this, [this] {
        m_errors = (m_errors + m_job.readAllStandardError()).right(8192);
    });
    connect(&m_job, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
        finish(status == QProcess::NormalExit ? code : 1);
    });
    connect(&m_job, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart) {
            m_errors = m_job.errorString().toUtf8();
            finish(1);
        }
    });
    const auto assets = dataDir() + "/assets";
    m_source = assets + "/Sintel.mp4";
    m_state = {{"file", "Sintel.mp4"}, {"sample", true}, {"width", 960}, {"height", 408},
               {"fps", 24.0}, {"duration", 5.0}, {"time", 3.125}, {"strength", 1.6}, {"previewUpscaled", false},
               {"audio", true}, {"codec", "H264"}, {"action", ""}, {"issue", ""},
               {"result", ""}, {"device", ""}, {"progress", 0.0}};
    setImages(assets);
}
Backend::~Backend() {
    if (m_job.state() != QProcess::NotRunning) {
        m_job.terminate();
        if (!m_job.waitForFinished(4000)) { m_job.kill(); m_job.waitForFinished(); }
    }
}
void Backend::setImages(const QString &folder) {
    for (const QString key : {"source", "depth", "stereo"}) {
        const auto file = key + (key == "stereo" ? ".jpg" : ".png");
        m_state[key] = folder.isEmpty() ? QUrl() : QUrl::fromLocalFile(folder + "/" + file);
    }
}
void Backend::setUpscale(bool enabled) {
    if (busy() || m_upscale == enabled) return;
    m_upscale = enabled;
    emit upscaleChanged();
}
void Backend::browse() { if (!busy()) m_picker.openVideo(); }
void Backend::load(const QUrl &url) {
    if (busy()) return;
    if (!url.isLocalFile()) { fail(tr("Choose a video on this computer.")); return; }
    m_pendingSource = url.toLocalFile();
    run("inspect", {m_pendingSource});
}
void Backend::run(const QString &action, const QStringList &args) {
    if (busy()) return;
    m_cancel = false;
    m_buffer.clear();
    m_errors.clear();
    m_action = action;
    m_state["action"] = action;
    m_state["progress"] = 0.0;
    m_state["issue"] = "";
    m_state["notice"] = "";
    if (action == "export") m_state["result"] = "";
    emit changed();
    m_job.start(python(), QStringList{worker(), action} + args + QStringList{"--model", model()});
}
void Backend::readEvents() {
    m_buffer += m_job.readAllStandardOutput();
    qsizetype pos;
    while ((pos = m_buffer.indexOf('\n')) >= 0) {
        const auto e = QJsonDocument::fromJson(m_buffer.left(pos)).object();
        m_buffer.remove(0, pos + 1);
        if (e.contains("device")) m_state["device"] = e["device"].toString();
        if (e["event"] == QStringLiteral("info")) {
            for (const QString key : {"width", "height", "duration", "codec"})
                m_state[key] = e[key].toVariant();
            const auto rate = e["fps"].toString().split('/');
            m_state["fps"] = rate.first().toDouble() / (rate.size() == 1 ? 1 : rate.last().toDouble());
            m_state["audio"] = !e["audio"].isNull();
        }
        if (e["event"] == QStringLiteral("progress")) {
            double duration = e["duration"].toDouble();
            m_state["progress"] = duration > 0 ? qBound(0.0, e["seconds"].toDouble() / duration, .999) : 0;
        }
        emit changed();
    }
}
void Backend::finish(int code) {
    readEvents();
    auto action = m_action;
    m_action.clear();
    m_state["action"] = "";
    if (m_cancel) {
        m_state["notice"] = tr("Cancelled");
    } else if (code != 0) {
        m_errors += m_job.readAllStandardError();
        const QByteArray last = m_errors.trimmed().split('\n').last();
        const auto json = QJsonDocument::fromJson(last).object();
        fail(json.value("error").toString(QString::fromUtf8(last).left(600)));
    } else if (action == "inspect") {
        m_source = m_pendingSource;
        m_state["file"] = QFileInfo(m_source).fileName();
        m_state["sample"] = false;
        m_state["result"] = "";
        setImages({});
        m_state["time"] = 0;
        preview(0, m_state["strength"].toDouble());
        return;
    } else if (action == "preview") {
        const auto oldFolder = m_state["source"].toUrl().toLocalFile();
        setImages(m_previewDir);
        if (!oldFolder.isEmpty() && QFileInfo(oldFolder).absolutePath().startsWith(m_temp.path() + "/"))
            QDir(QFileInfo(oldFolder).absolutePath()).removeRecursively();
        m_state["time"] = m_second;
        m_state["strength"] = m_strength;
        m_state["previewUpscaled"] = m_upscale;
    } else if (action == "export") {
        m_state["result"] = m_output;
        m_state["progress"] = 1.0;
        m_state["notice"] = tr("Export complete");
    }
    emit changed();
}
void Backend::preview(double second, double strength) {
    if (busy()) return;
    if (!m_temp.isValid()) { fail(tr("Could not create a preview folder.")); return; }
    m_previewDir = m_temp.filePath(QUuid::createUuid().toString(QUuid::Id128));
    m_strength = strength;
    m_second = second;
    run("preview", {m_source, m_previewDir, "--time", QString::number(second, 'f', 6),
                     "--strength", QString::number(strength), "--upscale", m_upscale ? "2" : "1"});
}
void Backend::exportVideo(double strength, bool half) {
    if (busy()) return;
    m_strength = strength;
    m_half = half;
    m_exportUpscale = m_upscale;
    const QFileInfo src(m_source);
    const auto dir = m_state["sample"].toBool() ? QStandardPaths::writableLocation(QStandardPaths::DownloadLocation)
                                               : src.absolutePath();
    const QString suffix = (m_upscale ? QStringLiteral("_2x") : QString())
                         + (half ? "_LR_HSBS.mp4" : "_LR_SBS.mp4");
    m_picker.exportVideo(QUrl::fromLocalFile(QDir(dir).filePath(src.completeBaseName() + suffix)));
}
void Backend::cancel() { if (busy()) { m_cancel = true; m_job.terminate(); } }
void Backend::fail(const QString &message) {
    m_state["issue"] = message.isEmpty() ? tr("Could not complete the operation.") : message;
    emit changed();
}
void Backend::openResult() {
    if (!m_state["result"].toString().isEmpty())
        QDesktopServices::openUrl(QUrl::fromLocalFile(m_state["result"].toString()));
}
