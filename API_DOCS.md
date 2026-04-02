# API Documentation: Stream Data Partner Proxy

Service ini bertindak sebagai proxy aman untuk mengakses **Stream Data Partner API** dari InderaAgri.  
Dengan menggunakan proxy ini, frontend tidak perlu menyimpan API key secara langsung – cukup panggil endpoint proxy yang sudah dilindungi di backend.

## Base URL

Setelah deploy, service akan tersedia di:

- **Lokal Docker**: `http://localhost:8000`
- **Render.com**: `https://nama-service.onrender.com`

> Contoh asumsi: `https://stream-proxy.onrender.com`

## Endpoint

### GET `/stream-data`

Mengambil data telemetri dan agregasi dari gateway dan device yang terotorisasi.

#### Authentication

Tidak diperlukan header khusus dari frontend – API key sudah disimpan di environment variable proxy.  
Frontend hanya perlu memanggil endpoint ini tanpa menyertakan `X-API-Key`.

#### Query Parameters

| Parameter                 | Tipe                     | Required | Default          | Deskripsi                                                                                                                                 |
| ------------------------- | ------------------------ | -------- | ---------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `gateway_serial_no`       | string                   | **Yes**  | -                | Serial number gateway yang sudah terdaftar.                                                                                               |
| `device_stream_serial_no` | string                   | No       | `""`             | Filter untuk satu device tertentu di bawah gateway.                                                                                       |
| `start_time`              | string (RFC3339/ISO8601) | No       | 24 jam yang lalu | Waktu awal dalam format UTC atau dengan offset. Contoh: `2026-03-20T00:00:00Z` atau `2026-03-20T00:00:00+07:00`. Maksimal rentang 7 hari. |
| `end_time`                | string (RFC3339/ISO8601) | No       | sekarang         | Waktu akhir dalam format yang sama.                                                                                                       |

#### Contoh Request (Frontend JavaScript)

```javascript
// Mengambil data semua device dalam 24 jam terakhir
fetch(
  "https://stream-proxy.onrender.com/stream-data?gateway_serial_no=IA-G-2CF7F11370400030",
)
  .then((res) => res.json())
  .then((data) => console.log(data));

// Filter device spesifik dan rentang waktu tertentu
const url = new URL("https://stream-proxy.onrender.com/stream-data");
url.searchParams.append("gateway_serial_no", "IA-G-2CF7F11370400030");
url.searchParams.append("device_stream_serial_no", "IA-S-8FC1CD7BC882C558");
url.searchParams.append("start_time", "2026-03-20T00:00:00Z");
url.searchParams.append("end_time", "2026-03-27T00:00:00Z");

fetch(url)
  .then((res) => res.json())
  .then((data) => console.log(data));
```

## Contoh Response Sukses (HTTP 200)

```json
{
  "message": "Success",
  "data": [
    {
      "ingest_time": "2026-03-27T11:45:00Z",
      "gateway_serial_no": "IA-G-2CF7F11370400030",
      "device_stream_serial_no": "IA-S-8FC1CD7BC882C558",
      "device_type_id": "8b584a-...",
      "data_calc_time_resolution": "1h",
      "data_calc": {
        "temperature": 24.5,
        "humidity": 68.2
      }
    }
  ]
}
```

> **Catatan tentang `data_calc`**: Objek ini bersifat dinamis. Field yang tersedia tergantung jenis device dan dapat mencakup `temperature`, `humidity`, `soil_moisture`, `pressure`, dll.

## Error Response

Proxy akan meneruskan status code dari API partner atau menghasilkan errornya sendiri.

| HTTP Status | Pesan (contoh)                              | Penyebab                                                         |
| ----------- | ------------------------------------------- | ---------------------------------------------------------------- |
| 400         | `gateway_serial_no tidak boleh kosong`      | Parameter `gateway_serial_no` tidak diisi atau hanya spasi.      |
| 400         | `Format datetime harus RFC3339/ISO8601 ...` | Format `start_time` atau `end_time` salah.                       |
| 400         | `start_time harus <= end_time`              | Urutan waktu terbalik.                                           |
| 400         | `Rentang waktu tidak boleh melebihi 7 hari` | Selisih lebih dari 7 hari.                                       |
| 401         | `Unauthorized`                              | API key tidak valid (terjadi jika env variable salah).           |
| 403         | `Forbidden`                                 | Gateway tidak di-whitelist untuk API key tersebut.               |
| 502         | `Error menghubungi partner API`             | Gangguan jaringan atau DNS.                                      |
| 504         | `Gateway timeout dari partner API`          | API partner tidak merespon dalam batas waktu (default 45 detik). |

**Contoh body error response (dari proxy atau partner API):**

```json
{
  "detail": "Rentang waktu tidak boleh melebihi 7 hari"
}
```

atau dari partner API bisa berformat lain, namun tetap dalam JSON.

## Catatan untuk Frontend

- **CORS** – Jika frontend berjalan di domain berbeda, pastikan proxy sudah mengaktifkan CORS. (Jika belum, tambahkan middleware CORS di `main.py`.)
- **Timezone** – Selalu gunakan waktu dalam UTC (`Z`) untuk menghindari kebingungan. Contoh: `new Date().toISOString()` menghasilkan format yang benar.
- **Rentang waktu** – Maksimal 7 hari. Jika frontend membutuhkan lebih, lakukan beberapa request terpisah.
- **Loading & Error** – Tangani status `504` dan `502` dengan retry mechanism di frontend (misalnya exponential backoff).

## Health Check

### `GET /health`

Digunakan untuk memantau ketersediaan service.

**Response:**

```json
{
  "status": "healthy",
  "service": "stream-data-proxy"
}
```

## Deployment & Environment

Proxy dapat dijalankan di mana saja (VPS, Render, Railway, atau lokal) dengan menyetel environment variable berikut:

| Variable               | Wajib | Default                             | Deskripsi                                   |
| ---------------------- | ----- | ----------------------------------- | ------------------------------------------- |
| `PARTNER_API_KEY`      | Ya    | -                                   | API key yang diberikan oleh InderaAgri.     |
| `HTTPX_TIMEOUT`        | Tidak | `30.0`                              | Timeout request ke partner API dalam detik. |
| `PARTNER_API_BASE_URL` | Tidak | `https://2368913-api.inderaagri.id` | Base URL partner API (jika berubah).        |

**Contoh pengaturan di Render.com:**

- Masuk ke dashboard service → Environment Variables
- Tambahkan `PARTNER_API_KEY` dengan nilai asli
- (Opsional) `HTTPX_TIMEOUT=45.0`

**Contoh file `.env` untuk lokal:**

```ini
PARTNER_API_KEY=01KMPSA4ZZVSXG638S8W6ESVSE
HTTPX_TIMEOUT=45.0
```

# Kode Status Ringkasan

| Kode | Keterangan                                                                                |
| ---- | ----------------------------------------------------------------------------------------- |
| 200  | Sukses, data tersedia (bisa berupa array kosong jika tidak ada data dalam rentang waktu). |
| 400  | Kesalahan pada parameter request (validasi gagal, format salah, atau rentang >7 hari).    |
| 401  | API key tidak valid (periksa konfigurasi environment variable di server).                 |
| 403  | Gateway tidak diizinkan untuk API key yang digunakan.                                     |
| 502  | Gagal terhubung ke API partner (network error atau DNS).                                  |
| 504  | Timeout dari API partner (melebihi `HTTPX_TIMEOUT`).                                      |
| 500  | Internal server error pada proxy (jarang terjadi, laporkan jika muncul).                  |

---

**Dokumentasi ini berlaku untuk versi 1.0.0 service proxy.**  
Untuk pertanyaan lebih lanjut, hubungi tim backend.
