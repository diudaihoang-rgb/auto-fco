# Nâng cấp thẻ FC Online

Công cụ Windows ghi lại vùng nhận diện và vị trí bấm trên cửa sổ game. Có thể chọn cấp hiện tại và mục tiêu trong khoảng **+1 đến +13**. Khi chạy, công cụ dùng hồ sơ đã ghi để chọn nguyên liệu, gửi lượt nâng cấp và đọc cấp thẻ sau lượt.

## Mở chương trình

1. Giải nén cả gói vào một thư mục. Cài [Python 3.10 trở lên cho Windows](https://www.python.org/downloads/windows/) với Tcl/Tk và Python Launcher.
2. Mở **Chay-Windows.cmd**. Lần đầu cần mạng để tải Pillow. Môi trường Python riêng và hồ sơ hiệu chỉnh được lưu trong `%LOCALAPPDATA%\FCUpgrade`.
3. Mở FC Online ở chế độ cửa sổ. Giữ cùng độ phân giải và tỷ lệ hiển thị khi ghi mẫu và chạy.

## Hiệu chỉnh một cấp

1. Trong tab **Hiệu chỉnh**, chọn **Cấp thẻ hiện tại**. Mở đúng thẻ cần nâng trong game.
2. Bấm **Chụp bước mới**, rồi chuyển sang game trong 5 giây. Trên ảnh xem trước, kéo khoanh vùng chữ hoặc biểu tượng xác nhận đúng màn hình. Chọn điểm trên nút hoặc ô nguyên liệu sẽ được bấm.
3. Làm lần lượt với các thao tác thực tế của bạn, chẳng hạn chọn từng ô nguyên liệu, **Tiếp theo**, rồi **Nâng cấp**. Ghi vùng nhận diện ở bước đầu có cấp thẻ hiện tại. Với các bước chọn phôi, khoanh dấu hiệu xác định đúng trạng thái danh sách. Công cụ bấm vào vị trí đã ghi nên thứ tự nguyên liệu trên màn hình cần đúng với hồ sơ.
4. Ghi mẫu **Thành công +1 cấp** và **Thất bại** từ các màn hình kết quả đã quan sát. Vùng thành công cần cho thấy **cấp thẻ mới**. Nếu bạn muốn công cụ tiếp tục sau khi thành công, bật **Click để đóng kết quả** và ghi điểm bấm nút **Tiếp**. Với trường hợp game tăng hai cấp, thêm mẫu **Thành công +2 cấp** nếu sử dụng nguyên liệu cùng loại có thể tạo kết quả đó. Nếu kết quả xuất hiện mà chưa có mẫu khớp, công cụ dừng.
5. Hiệu chỉnh các cấp từ mức bắt đầu đến ngay dưới mục tiêu. Dùng **Sao chép từ cấp trước** để lấy lại danh sách bước, rồi chụp lại các bước có dấu hiệu thay đổi. Cấp +13 là đích nên không cần ghi luồng thao tác cho cấp này.

Ưu tiên vùng nhỏ, rõ chữ và ít hiệu ứng động.

## Số phôi theo cấp đích

Trong tab **Quy tắc phôi**, đặt số phôi từ 1 đến 5 cho từng cấp đích **+2 đến +13**. Có thể điền cùng một số cho cả bảng. Ví dụ, hàng **+7** áp dụng cho lượt nâng từ **+6 lên +7**.

Khi ghi hoặc chụp lại một bước bấm vào ô nguyên liệu, đánh dấu **Chọn phôi**. Khi bật áp dụng bảng, chương trình đếm các bước đã đánh dấu và kiểm tra số lượng cho mọi cấp trong lượt chạy trước khi gửi thao tác chuột. Nếu thiếu hoặc thừa bước, nhật ký sẽ chỉ ra cấp cần chỉnh. Bảng kiểm tra các bước trong hồ sơ. Vị trí và thứ tự nguyên liệu vẫn lấy từ các bước đã ghi trên giao diện game.

Hồ sơ cũ vẫn có thể dùng. Các công tắc mới mặc định tắt.

## Kiểm tra OVR trước khi chọn phôi

1. Cài Tesseract OCR cho Windows với dữ liệu nhận diện tiếng Anh. Nếu cài ngoài thư mục mặc định, thêm thư mục chứa `tesseract.exe` vào PATH. [Hướng dẫn cài Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html#windows)
2. Trong **Quy tắc phôi**, đặt **OVR thấp** và **OVR cao** cho cấp đích. Có thể chọn **Điền khoảng OVR** để áp dụng cùng một khoảng cho các cấp. Ví dụ, đặt **55–80** ở hàng **+7** cho lượt nâng từ **+6 lên +7**.
3. Trong **Hiệu chỉnh**, chụp từng bước **Chọn phôi**, chọn **Khoanh OVR** và kéo khung ôm sát chữ số trong cột OVR, cùng hàng với ô bạn sẽ bấm. Chừa cột **Thẻ** và mũi tên màu ra ngoài khung. Bấm **Đọc thử OVR** để so kết quả với số trong game rồi lưu bước.
4. Bật **Kiểm tra khoảng OVR của phôi**. Trước mỗi bước chọn phôi, chương trình đọc OVR của hàng đã hiệu chỉnh. Khi giá trị nằm ngoài khoảng, ảnh đổi trong lúc đọc hoặc bộ đọc thiếu chắc chắn, chương trình dừng trước khi chọn thẻ đó. Việc đổi sang một hàng khác được thực hiện trong hồ sơ hiệu chỉnh.

Tesseract chỉ cần thiết khi dùng tính năng OVR. Hồ sơ đặt số phôi như cũ vẫn chạy với cài đặt mặc định.

## Chạy

Trong tab **Lượt chạy**, chọn **Thẻ hiện tại**, **Mức mục tiêu** và **Số lượt tối đa**. Chọn **Kiểm tra nhận diện** để thử khớp bước đầu mà không bấm chuột. Khi đã kiểm tra hồ sơ, chọn **Bắt đầu nâng cấp** và chuyển lại game sau khi công cụ thu nhỏ.

Chương trình dừng khi đạt mục tiêu, hết lượt, nhận diện kết quả thất bại, mất cửa sổ game hoặc hết thời gian chờ một màn hình khớp. Nhấn **F8** để dừng. Nếu game tăng hai cấp vượt mức đích, nhật ký ghi mức thực tế và công cụ dừng sau kết quả đó.

Bạn có thể bật **Âm báo kết quả** và **Lưu ảnh kết quả**. Ảnh thành công hoặc thất bại được lưu dưới dạng PNG trong `%LOCALAPPDATA%\FCUpgrade\results`. Nhật ký hiển thị đường dẫn của ảnh.

Bản này cần hồ sơ được ghi từ giao diện của bạn. Chưa kèm mẫu hình ảnh FC Online. Phần xử lý đã được thử với màn hình mô phỏng. Thao tác chuột và chụp cửa sổ vẫn cần kiểm tra trên Windows với game đang mở.

[Giới thiệu hệ thống nâng cấp +13 của Garena](https://fconline.garena.vn/he-thong-nang-cap-2/)
