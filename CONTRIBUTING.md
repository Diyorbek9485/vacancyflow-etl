# Работа над VacancyFlow

1. Создайте issue с ID из `docs/backlog.md` и критериями приёмки.
2. От `main` создайте ветку: `feature/ETL-02-hh-connector`, `fix/DATA-03-duplicate-key`, `docs/OPS-01-runbook` или `test/QA-01-data-cases`.
3. Делайте небольшие коммиты в повелительном наклонении, например `feat: add hh.ru connector` или `fix: reject invalid vacancy url`.
4. Не вносите прямые изменения в `main`; откройте Pull Request и добавьте `Closes #<номер issue>`.
5. Дождитесь CI: Python compile, тесты, fixtures, pip-audit, Compose parse, Docker build.
6. Второй участник выполняет review; автор устраняет блокирующие замечания. Слияние допускается после успешных проверок и хотя бы одного approve.
7. Удалите ветку после слияния. Если принятое изменение нужно отменить, используйте `git revert <commit>` и отправьте отмену через новый Pull Request.

В небольшой команде участники по очереди проверяют код друг друга. Для изменения схемы данных или API согласование владельца интеграции обязательно.
