# CashBack Affiliate

Xây dựng ứng dụng di động hoàn tiền khi mua sắm trực tuyến dựa trên mô hình tiếp thị liên kết.

Môn học: Phát triển ứng dụng cho các thiết bị di động. Lớp học phần: INT1449-20261-04.

| Thành viên | Mã sinh viên |
| --- | --- |
| Hoàng Văn Kỳ (nhóm trưởng) | B24DCCC171 |
| Nguyễn Đức Dũng | B24DCCC081 |
| Nguyễn Quang Huy | B24DCCC147 |
| Mạc Đức Dương | B24DCCC087 |

Đây là mã nguồn của ứng dụng Android phiên bản 0.50.5 và máy chủ đi kèm.

## Cấu trúc

| Thư mục | Nội dung |
| --- | --- |
| `android/firebaseApp` | Ứng dụng chính (Java). `src/debug` là phần Xem bản mẫu, chỉ có trong bản debug |
| `android/app` | Màu, biểu tượng, thành phần giao diện dùng chung và một bản demo ngoại tuyến |
| `cashback` | Máy chủ Python: API cho ứng dụng, bot Telegram, sổ ví, web quản trị (`admin_web`) |
| `tests` | Kiểm thử của máy chủ và web quản trị |
| Các tệp `.cmd` | Cài thư viện và chạy từng phần của máy chủ |

## Ứng dụng Android

Cần Android Studio, JDK 17 trở lên, Android SDK Platform 35, Build Tools 36.0.0.

1. Làm theo mục Cấu hình Firebase bên dưới để có tệp `google-services.json`. Chưa có tệp này thì Gradle chỉ mở được bản demo `app`.
2. Mở thư mục `android` bằng Android Studio, đợi đồng bộ Gradle.
3. Dựng và kiểm thử, chạy trong thư mục `android`:

```
gradlew.bat :firebaseApp:assembleDebug
gradlew.bat testDebugUnitTest
```

Tệp APK nằm ở `firebaseApp/build/outputs/apk/debug/`. Ở trang đăng nhập, bấm **Xem bản mẫu** để xem các màn hình bằng dữ liệu giả, không cần máy chủ.

### Cấu hình Firebase

1. Mở https://console.firebase.google.com/, tạo dự án, chọn **Add app → Android**.
2. Nhập tên gói `vn.daicaky.hoanphi`. Thêm SHA-1 của khóa ký, xem bằng lệnh `gradlew.bat :app:signingReport` trong thư mục `android`.
3. Vào **Authentication → Sign-in method**, bật **Email/Password** và **Google**.
4. Tải lại `google-services.json` sau khi bật Google, đặt vào `android/firebaseApp/`.
5. Trong Android Studio chọn **File → Sync Project with Gradle Files**.

Khi lỗi thiếu Web client ID hoặc SHA-1: kiểm tra tên gói, SHA-1, mục Google đã bật, rồi tải lại tệp cấu hình.

## Máy chủ

Cần Windows và Python 3.12.

1. Chạy `setup-api.cmd` để tạo môi trường `.venv` và cài thư viện.
2. Chạy kiểm thử: `.venv\Scripts\python.exe -m unittest discover -s tests`
3. Thử bot với dữ liệu giả: chép `.env.example` thành `.env`, điền token bot và ID Telegram của bạn, giữ `APP_MODE=mock`, rồi chạy `.venv\Scripts\python.exe -m cashback.bot`.

Dùng dữ liệu thật cần thêm khóa AddLiveTag, mã affiliate của bạn và `ADMIN_USER_IDS` trong `.env`, sau đó chạy `run-live.cmd` (bot và đồng bộ đơn), `run-pair.cmd` (API cho ứng dụng) và `run-admin.cmd` (web quản trị, tại http://127.0.0.1:8765). `khong-can-cap.cmd on` bật đường mạng riêng Tailscale.

## Những thứ không kèm theo

Bộ mã nguồn không có tệp `.env`, khóa API, token bot, `google-services.json`, khóa ký, chứng chỉ, cơ sở dữ liệu và dữ liệu người dùng. Các tệp này thuộc hệ thống đang chạy.
