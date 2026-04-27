# NeverLose License Server

Ten folder jest gotowy do wrzucenia na hosting typu Render, Railway albo Koyeb.

## Start command

```text
python server.py
```

## Zmienne srodowiskowe

```text
APP_ID=neverlose
ADMIN_TOKEN=wpisz_swoje_haslo_admina
```

Hosting zwykle sam ustawia `PORT`. Lokalnie mozesz zostawic `PORT=8787`.

## Po deployu

1. Otworz `https://twoj-serwer/admin`.
2. Wpisz `ADMIN_TOKEN`.
3. Tworz klucze przyciskiem `Create key`.
4. W programie trzeba ustawic `serverUrl` na publiczny adres serwera, np. `https://twoj-serwer.onrender.com`.

## Uwaga o darmowych hostingach

Darmowe instancje moga zasypiac albo resetowac pliki. Jesli hosting resetuje dysk, baza `licenses.db` moze zniknac po restarcie. Na stale uzyj hostingu z persistent disk albo zewnetrznej bazy danych.
