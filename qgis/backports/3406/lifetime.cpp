// SPDX-License-Identifier: GPL-2.0-or-later
#include "qgsauthconfigurationstoragedb.h"
#include <QCoreApplication>
#include <QSemaphore>
#include <QThread>
#include <QSqlDatabase>
#include <memory>
#include <cstdio>
#include <cstdlib>

int main(int argc, char **argv)
{
  QCoreApplication app(argc, argv);
  for (int i = 0; i < 300; ++i)
  {
    const int mode = i % 3;
    auto storage = std::make_unique<QgsAuthConfigurationStorageDb>(
      QMap<QString, QVariant>{{"driver", "QSQLITE"}, {"database", ":memory:"}});
    QSemaphore ready, finish;
    QString name;
    bool opened = false;
    std::unique_ptr<QThread> worker(QThread::create([&] {
      {
        auto db = storage->authDatabaseConnection();
        name = db.connectionName();
        opened = db.isOpen();
      }
      ready.release();
      finish.acquire();
    }));
    worker->start();
    if (!ready.tryAcquire(1, 5000)) std::abort();
    bool ok = opened && QSqlDatabase::contains(name);
    if (!ok) std::abort();
    // Directly distinguish the patched receiver from the old thread context.
    if (mode == 0)
      ok = ok && QObject::disconnect(worker.get(), SIGNAL(finished()), storage.get(), nullptr);
    if (mode == 1)
      storage.reset();
    finish.release();
    if (!worker->wait(5000)) std::abort();
    // Live storage must still remove the connection when the worker exits.
    ok = ok && QSqlDatabase::contains(name) == (mode != 2);
    storage.reset();
    if (QSqlDatabase::contains(name)) QSqlDatabase::removeDatabase(name);
    if (!ok) { std::fprintf(stderr, "Failed at iteration %d\n", i); return 1; }
  }
  std::puts("PASS: 100 receiver checks, 100 owner-first and 100 worker-first exits");
}
