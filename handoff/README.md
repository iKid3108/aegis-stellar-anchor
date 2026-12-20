# Koordinasi Pusat Aegis Quartet (ECS)

Folder ini adalah sumber kebenaran untuk antrean tugas dan status tim selama VM ML AI Code boleh mati.

- `queue.json` — antrean tugas (`pending`, `in_progress`, `blocked`, `done`)
- `status.md` — catatan status terbaru (append, ber-timestamp)

## CLI

`/usr/local/bin/aegis-vm-queue` (alias `aegis-queue`):

```bash
aegis-vm-queue add "Judul tugas" --detail "Konteks" --by diki
aegis-vm-queue list [--status pending] [--json]
aegis-vm-queue claim <id> --by kimi
aegis-vm-queue note "Update status" --by kimi
aegis-vm-queue done <id> --note "Hasil"
aegis-vm-queue block <id> --note "Alasan"
aegis-vm-queue status
```

Folder ini milik `aegis:aegis` (mode 750), jadi agen Kimi di ECS bisa memanggil CLI lewat tool `run_shell`.

## Salinan git

Salinan snapshot JSON/Markdown ada di repo `iKid3108/aegis-stellar-anchor` folder `handoff/` (perbarui dengan `scripts/sync_handoff.sh` di ECS).

Jangan menaruh rahasia (password, token, private key) di file mana pun di folder ini.
