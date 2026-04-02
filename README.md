# Stream Data Partner API Proxy

FastAPI proxy untuk mengakses Stream Data Partner API dengan validasi lengkap, retry, dan dukungan Docker.

## 🚀 Deploy ke Render.com

1. Push kode ke GitHub.
2. Login ke [Render](https://render.com), klik **New Web Service**.
3. Hubungkan repository → pilih **Docker** sebagai environment.
4. Tambahkan environment variable:
   - `PARTNER_API_KEY` = (API key asli Anda)
5. Klik **Create Web Service**.

Service akan online di `https://nama-service.onrender.com`.

## 🐳 Deploy Lokal dengan Docker Compose

```bash
cp .env.example .env
# isi PARTNER_API_KEY di file .env
docker-compose up -d
```
