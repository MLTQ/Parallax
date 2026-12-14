#pragma once
#include <QObject>
#include <QProcess>
#include <QTemporaryDir>
#include <QVariantMap>
#include <QUrl>
#include "portalfilepicker.h"

class Backend : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool upscale READ upscale WRITE setUpscale NOTIFY upscaleChanged)
    Q_PROPERTY(QVariantMap state READ state NOTIFY changed)
public:
    explicit Backend(QObject *parent = nullptr);
    ~Backend() override;
    QVariantMap state() const { return m_state; }
    bool upscale() const { return m_upscale; }
    void setUpscale(bool enabled);
    Q_INVOKABLE void browse();
    Q_INVOKABLE void load(const QUrl &url);
    Q_INVOKABLE void preview(double second, double strength);
    Q_INVOKABLE void exportVideo(double strength, bool half);
    Q_INVOKABLE void cancel();
    Q_INVOKABLE void openResult();
    static QString dataDir();
    static QString python();
    static QString worker();
    static QString model();
signals:
    void changed();
    void upscaleChanged();
private:
    void run(const QString &action, const QStringList &args);
    void readEvents();
    void finish(int code);
    void setImages(const QString &folder);
    void fail(const QString &message);
    bool busy() const { return !m_action.isEmpty(); }

    PortalFilePicker m_picker;
    QProcess m_job;
    QTemporaryDir m_temp;
    QVariantMap m_state;
    QString m_action, m_source, m_pendingSource, m_previewDir, m_output;
    QByteArray m_buffer, m_errors;
    double m_strength = 1.6, m_second = 0;
    bool m_upscale = false, m_exportUpscale = false;
    bool m_half = false, m_cancel = false;
};
