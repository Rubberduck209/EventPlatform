-- ==============================================================================
-- ĐỒ ÁN CUỐI KỲ: MÔN KIẾN TRÚC HƯỚNG DỊCH VỤ (SOA)
-- HỆ THỐNG: NỀN TẢNG QUẢN LÝ SỰ KIỆN VÀ BÁN VÉ (EVENT MANAGEMENT PLATFORM)
-- KIẾN TRÚC: Database-per-Service (MySQL 8.0+)
-- FILE: schema.sql (Bao gồm Cấu trúc Bảng & Dữ liệu Mẫu Seed Test)
-- ==============================================================================


-- ==============================================================================
-- 1. IDENTITY SERVICE DATABASE
-- Quản lý: Tài khoản, xác thực, phân quyền (RBAC), duyệt Organizer, gán quyền Staff
-- ==============================================================================
CREATE DATABASE IF NOT EXISTS `identity_db` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `identity_db`;

DROP TABLE IF EXISTS `event_staff_assignments`;
DROP TABLE IF EXISTS `staff_profiles`;
DROP TABLE IF EXISTS `organizer_profiles`;
DROP TABLE IF EXISTS `users`;

-- Bảng tài khoản người dùng
CREATE TABLE `users` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `email` VARCHAR(191) NOT NULL,
    `password_hash` VARCHAR(255) DEFAULT NULL COMMENT 'NULL nếu đăng nhập bằng Google OAuth',
    `full_name` VARCHAR(100) NOT NULL,
    `phone` VARCHAR(20) DEFAULT NULL,
    `role` ENUM('CUSTOMER', 'ORGANIZER', 'STAFF', 'ADMIN') NOT NULL DEFAULT 'CUSTOMER',
    `status` ENUM('ACTIVE', 'INACTIVE', 'PENDING_APPROVAL') NOT NULL DEFAULT 'ACTIVE',
    `google_id` VARCHAR(100) DEFAULT NULL,
    `auth_provider` VARCHAR(20) NOT NULL DEFAULT 'LOCAL',
    `avatar_url` VARCHAR(255) DEFAULT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_users_email` (`email`),
    UNIQUE KEY `uk_users_google_id` (`google_id`),
    KEY `idx_users_role_status` (`role`, `status`)
) ENGINE=InnoDB;

-- Hồ sơ ban tổ chức (cần Admin phê duyệt)
CREATE TABLE `organizer_profiles` (
    `user_id` BIGINT UNSIGNED NOT NULL,
    `organization_name` VARCHAR(191) NOT NULL,
    `tax_code` VARCHAR(50) DEFAULT NULL,
    `contact_phone` VARCHAR(20) NOT NULL,
    `business_license_url` VARCHAR(255) DEFAULT NULL,
    `approval_status` ENUM('PENDING', 'APPROVED', 'REJECTED') NOT NULL DEFAULT 'PENDING',
    `approved_by_admin_id` BIGINT UNSIGNED DEFAULT NULL,
    `approved_at` TIMESTAMP NULL DEFAULT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`user_id`),
    CONSTRAINT `fk_organizer_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Hồ sơ nhân viên thuộc Ban tổ chức (tách riêng khỏi bảng users)
CREATE TABLE `staff_profiles` (
    `user_id` BIGINT UNSIGNED NOT NULL,
    `organizer_id` BIGINT UNSIGNED NOT NULL COMMENT 'Ban tổ chức quản lý nhân viên này',
    `username` VARCHAR(100) NOT NULL COMMENT 'Tên đăng nhập nhân viên trong phạm vi Ban tổ chức',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`user_id`),
    UNIQUE KEY `uk_staff_org_username` (`organizer_id`, `username`),
    KEY `idx_staff_organizer` (`organizer_id`),
    CONSTRAINT `fk_staff_profile_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_staff_profile_organizer` FOREIGN KEY (`organizer_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Phân công nhân viên cho từng sự kiện và quyền hạn
CREATE TABLE `event_staff_assignments` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `event_id` BIGINT UNSIGNED NOT NULL COMMENT 'Tham chiếu logic sang Event Service',
    `event_title` VARCHAR(255) DEFAULT NULL COMMENT 'Tên sự kiện',
    `staff_user_id` BIGINT UNSIGNED NOT NULL,
    `assigned_by_organizer_id` BIGINT UNSIGNED NOT NULL,
    `staff_role_title` VARCHAR(100) NOT NULL DEFAULT 'Nhân viên Soát vé' COMMENT 'Vai trò/chức danh cụ thể của nhân viên trong sự kiện này',
    `permissions` JSON NOT NULL COMMENT 'Ví dụ: ["CHECKIN", "VIEW_ATTENDEES"]',
    `is_active` BOOLEAN NOT NULL DEFAULT TRUE,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_event_staff` (`event_id`, `staff_user_id`),
    CONSTRAINT `fk_assignment_staff` FOREIGN KEY (`staff_user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ==============================================================================
-- DỮ LIỆU TEST MẪU (SEED DATA) CHO IDENTITY SERVICE
-- Mật khẩu mặc định cho tất cả các tài khoản mẫu: 123456
-- Chuỗi hash chuẩn bcrypt: $2b$10$9wE.I6uLrQ.xrM3aKVkg3uxp6KgU/cRcpR/2PItJcoZEEZ2OAEGOy
-- ==============================================================================
INSERT INTO `users` (`id`, `email`, `password_hash`, `full_name`, `phone`, `role`, `status`, `auth_provider`) VALUES
(1, 'admin', '$2b$10$9wE.I6uLrQ.xrM3aKVkg3uxp6KgU/cRcpR/2PItJcoZEEZ2OAEGOy', 'Quản Trị Viên Hệ Thống', '0999999999', 'ADMIN', 'ACTIVE', 'LOCAL'),
(2, 'admin@platform.com', '$2b$10$9wE.I6uLrQ.xrM3aKVkg3uxp6KgU/cRcpR/2PItJcoZEEZ2OAEGOy', 'Platform Administrator', '0999999999', 'ADMIN', 'ACTIVE', 'LOCAL'),
(3, 'customer1@gmail.com', '$2b$10$9wE.I6uLrQ.xrM3aKVkg3uxp6KgU/cRcpR/2PItJcoZEEZ2OAEGOy', 'Nguyễn Văn An', '0901111222', 'CUSTOMER', 'ACTIVE', 'LOCAL'),
(4, 'customer2@gmail.com', '$2b$10$9wE.I6uLrQ.xrM3aKVkg3uxp6KgU/cRcpR/2PItJcoZEEZ2OAEGOy', 'Trần Thị Bích', '0902222333', 'CUSTOMER', 'ACTIVE', 'LOCAL'),
(5, 'customer3@tdtu.edu.vn', '$2b$10$9wE.I6uLrQ.xrM3aKVkg3uxp6KgU/cRcpR/2PItJcoZEEZ2OAEGOy', 'Lê Hoàng Nam (Sinh viên TDTU)', '0903333444', 'CUSTOMER', 'ACTIVE', 'LOCAL'),
(6, 'organizer@gmail.com', '$2b$10$9wE.I6uLrQ.xrM3aKVkg3uxp6KgU/cRcpR/2PItJcoZEEZ2OAEGOy', 'Công ty Sự Kiện TDTU', '0918888999', 'ORGANIZER', 'ACTIVE', 'LOCAL'),
(7, 'staff@gmail.com', '$2b$10$9wE.I6uLrQ.xrM3aKVkg3uxp6KgU/cRcpR/2PItJcoZEEZ2OAEGOy', 'Phạm Minh Quân', '0987654321', 'STAFF', 'ACTIVE', 'LOCAL'),
(8, 'staff1@gmail.com', '$2b$10$9wE.I6uLrQ.xrM3aKVkg3uxp6KgU/cRcpR/2PItJcoZEEZ2OAEGOy', 'Nguyễn Văn Soát Vé 1', '0981112233', 'STAFF', 'ACTIVE', 'LOCAL'),
(9, 'pending_org@gmail.com', '$2b$10$9wE.I6uLrQ.xrM3aKVkg3uxp6KgU/cRcpR/2PItJcoZEEZ2OAEGOy', 'Công ty Tổ chức Giải trí Trẻ', '0912345678', 'CUSTOMER', 'PENDING_APPROVAL', 'LOCAL');

INSERT INTO `organizer_profiles` (`user_id`, `organization_name`, `tax_code`, `contact_phone`, `business_license_url`, `approval_status`, `approved_by_admin_id`, `approved_at`) VALUES
(6, 'Công ty TNHH Tổ Chức Sự Kiện TDTU', '0312345678', '0918888999', 'https://example.com/giay-phep-tdtu.pdf', 'APPROVED', 1, NOW()),
(9, 'Công ty Cổ phần Giải trí Trẻ Việt Nam', '0398765432', '0912345678', 'https://example.com/giay-phep-tre.pdf', 'PENDING', NULL, NULL);

INSERT INTO `staff_profiles` (`user_id`, `organizer_id`, `username`) VALUES
(7, 6, 'staff@gmail.com'),
(8, 6, 'staff1@gmail.com');

INSERT INTO `event_staff_assignments` (`id`, `event_id`, `event_title`, `staff_user_id`, `assigned_by_organizer_id`, `staff_role_title`, `permissions`, `is_active`) VALUES
(1, 1, 'TDTU Music Festival 2027', 7, 6, 'Nhân viên Soát vé Cổng A', '["CHECKIN", "VIEW_ATTENDEES"]', 1),
(2, 1, 'TDTU Music Festival 2027', 8, 6, 'Nhân viên Soát vé Cổng Fanzone', '["CHECKIN", "VIEW_ATTENDEES"]', 1),
(3, 2, 'AI & Cloud Microservices Summit 2027', 8, 6, 'Nhân viên Điểm danh Hội trường', '["CHECKIN", "VIEW_ATTENDEES"]', 1);


-- ==============================================================================
-- 2. EVENT SERVICE DATABASE
-- Quản lý: Sự kiện, địa điểm, khu vực (đứng/ghế), grid map ghế ngồi, loại vé, bảng giá
-- ==============================================================================
CREATE DATABASE IF NOT EXISTS `event_db` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `event_db`;

DROP TABLE IF EXISTS `ticket_pricing_rules`;
DROP TABLE IF EXISTS `ticket_types`;
DROP TABLE IF EXISTS `seats`;
DROP TABLE IF EXISTS `event_zones`;
DROP TABLE IF EXISTS `events`;
DROP TABLE IF EXISTS `event_categories`;

-- Danh mục sự kiện
CREATE TABLE `event_categories` (
    `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
    `name` VARCHAR(100) NOT NULL,
    `slug` VARCHAR(120) NOT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_category_slug` (`slug`)
) ENGINE=InnoDB;

-- Sự kiện
CREATE TABLE `events` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `organizer_id` BIGINT UNSIGNED NOT NULL COMMENT 'Tham chiếu logic sang Identity Service',
    `category_id` INT UNSIGNED NOT NULL,
    `title` VARCHAR(255) NOT NULL,
    `slug` VARCHAR(255) NOT NULL,
    `short_description` VARCHAR(500) DEFAULT NULL,
    `description` TEXT DEFAULT NULL,
    `banner_url` VARCHAR(255) DEFAULT NULL,
    `venue_name` VARCHAR(191) NOT NULL,
    `venue_address` VARCHAR(255) NOT NULL,
    `start_time` DATETIME NOT NULL,
    `end_time` DATETIME NOT NULL,
    `status` ENUM('DRAFT', 'PUBLISHED', 'ON_SALE', 'HAPPENING', 'COMPLETED', 'CANCELLED') NOT NULL DEFAULT 'DRAFT',
    `refund_policy` TEXT DEFAULT NULL,
    `cancel_reason` TEXT DEFAULT NULL COMMENT 'Lý do hủy sự kiện',
    `cancelled_at` DATETIME DEFAULT NULL COMMENT 'Thời điểm hủy sự kiện',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_events_slug` (`slug`),
    KEY `idx_events_organizer` (`organizer_id`),
    KEY `idx_events_status_time` (`status`, `start_time`),
    CONSTRAINT `fk_event_category` FOREIGN KEY (`category_id`) REFERENCES `event_categories` (`id`)
) ENGINE=InnoDB;

-- Phân khu sự kiện (Zone)
CREATE TABLE `event_zones` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `event_id` BIGINT UNSIGNED NOT NULL,
    `name` VARCHAR(100) NOT NULL,
    `zone_type` ENUM('STANDING', 'SEATED') NOT NULL,
    `total_capacity` INT UNSIGNED NOT NULL DEFAULT 0,
    `grid_rows` INT UNSIGNED DEFAULT NULL COMMENT 'Số hàng ghế nếu là SEATED (A..Z)',
    `grid_cols` INT UNSIGNED DEFAULT NULL COMMENT 'Số cột ghế nếu là SEATED (1..50)',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_zone_event` (`event_id`),
    CONSTRAINT `fk_zone_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Sơ đồ ghế ngồi theo lưới Grid Map
CREATE TABLE `seats` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `zone_id` BIGINT UNSIGNED NOT NULL,
    `row_index` INT UNSIGNED NOT NULL COMMENT 'Chỉ số hàng: 0, 1, 2...',
    `col_index` INT UNSIGNED NOT NULL COMMENT 'Chỉ số cột: 0, 1, 2...',
    `row_code` VARCHAR(10) NOT NULL COMMENT 'Mã hàng hiển thị: A, B, C...',
    `seat_number` INT UNSIGNED NOT NULL COMMENT 'Số thứ tự ghế: 1, 2, 3...',
    `seat_code` VARCHAR(20) NOT NULL COMMENT 'Mã ghế: A01, B12...',
    `is_disabled` BOOLEAN NOT NULL DEFAULT FALSE COMMENT 'Ghế bị vô hiệu hóa/bôi đen: lối đi, cột nhà',
    `seat_tier` VARCHAR(50) NOT NULL DEFAULT 'STANDARD' COMMENT 'Phân màu hạng ghế: VIP, STANDARD, STUDENT',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_zone_seat_coord` (`zone_id`, `row_index`, `col_index`),
    UNIQUE KEY `uk_zone_seat_code` (`zone_id`, `seat_code`),
    CONSTRAINT `fk_seat_zone` FOREIGN KEY (`zone_id`) REFERENCES `event_zones` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Loại vé
CREATE TABLE `ticket_types` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `event_id` BIGINT UNSIGNED NOT NULL,
    `zone_id` BIGINT UNSIGNED NOT NULL,
    `name` VARCHAR(100) NOT NULL,
    `description` VARCHAR(255) DEFAULT NULL,
    `total_quantity` INT UNSIGNED NOT NULL,
    `max_per_order` INT UNSIGNED NOT NULL DEFAULT 4 COMMENT 'Chống đầu cơ',
    `sale_start_time` DATETIME DEFAULT NULL COMMENT 'Thời điểm bắt đầu bán vé',
    `sale_end_time` DATETIME DEFAULT NULL COMMENT 'Thời điểm kết thúc bán vé (mặc định trước thời gian diễn ra sự kiện)',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_ticket_event` (`event_id`),
    KEY `idx_ticket_zone` (`zone_id`),
    CONSTRAINT `fk_ticket_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_ticket_zone` FOREIGN KEY (`zone_id`) REFERENCES `event_zones` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Quy tắc giá vé động
CREATE TABLE `ticket_pricing_rules` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `ticket_type_id` BIGINT UNSIGNED NOT NULL,
    `rule_name` VARCHAR(100) NOT NULL,
    `price` DECIMAL(12, 2) NOT NULL,
    `start_time` DATETIME NOT NULL,
    `end_time` DATETIME NOT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_pricing_ticket` (`ticket_type_id`, `start_time`, `end_time`),
    CONSTRAINT `fk_pricing_ticket` FOREIGN KEY (`ticket_type_id`) REFERENCES `ticket_types` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ==============================================================================
-- DỮ LIỆU TEST MẪU (SEED DATA) CHO EVENT SERVICE
-- ==============================================================================
INSERT INTO `event_categories` (`id`, `name`, `slug`) VALUES
(1, 'Âm nhạc & Concert', 'am-nhac-concert'),
(2, 'Hội thảo & Công nghệ', 'hoi-thao-cong-nghe'),
(3, 'Thể thao & Giải trí', 'the-thao-giai-tri'),
(4, 'Văn hóa & Nghệ thuật', 'van-hoa-nghe-thuat');

-- Các sự kiện mẫu bao phủ mọi trạng thái vòng đời
INSERT INTO `events` (`id`, `organizer_id`, `category_id`, `title`, `slug`, `short_description`, `description`, `venue_name`, `venue_address`, `start_time`, `end_time`, `status`, `refund_policy`, `cancel_reason`, `cancelled_at`) VALUES
(1, 6, 1, 'TDTU Music Festival 2027', 'tdtu-music-festival-2027', 'Đại nhạc hội sinh viên và công nghệ âm thanh ánh sáng 2027.', 'Sự kiện âm nhạc quy mô lớn với khu vực Khán đài ghế ngồi VIP/Standard và khu vực Fanzone đứng.', 'Sân vận động Đại học Tôn Đức Thắng', '19 Nguyễn Hữu Thọ, Phường Tân Phong, Quận 7, TP.HCM', DATE_ADD(NOW(), INTERVAL 30 DAY), DATE_ADD(NOW(), INTERVAL 30 DAY) + INTERVAL 4 HOUR, 'ON_SALE', 'Hoàn tiền 100% nếu hủy vé trước 7 ngày diễn ra sự kiện.', NULL, NULL),
(2, 6, 2, 'AI & Cloud Microservices Summit 2027', 'ai-cloud-microservices-summit-2027', 'Hội thảo chuyên sâu về Kiến trúc Hướng Dịch vụ, Cloud Native và AI.', 'Quy tụ các diễn giả công nghệ hàng đầu chia sẻ về thiết kế hệ thống phân tán chịu tải cao.', 'Hội trường 6B - Đại học Tôn Đức Thắng', '19 Nguyễn Hữu Thọ, Phường Tân Phong, Quận 7, TP.HCM', DATE_ADD(NOW(), INTERVAL 20 DAY), DATE_ADD(NOW(), INTERVAL 20 DAY) + INTERVAL 3 HOUR, 'ON_SALE', 'Hoàn tiền 100% trước 48 giờ diễn ra hội thảo.', NULL, NULL),
(3, 6, 4, 'Triển lãm Nghệ thuật Sắp đặt & Điêu khắc Trẻ', 'trien-lam-nghe-thuat-sap-dat-va-dieu-khac-tre', 'Triển lãm mỹ thuật của sinh viên mỹ thuật công nghiệp TDTU.', 'Sự kiện đang trong giai đoạn soạn thảo, chưa công bố bán vé ra công chúng.', 'Nhà thi đấu Đa năng TDTU', '19 Nguyễn Hữu Thọ, Phường Tân Phong, Quận 7, TP.HCM', DATE_ADD(NOW(), INTERVAL 45 DAY), DATE_ADD(NOW(), INTERVAL 46 DAY), 'DRAFT', 'Không hoàn tiền với vé tham quan triển lãm.', NULL, NULL),
(4, 6, 1, 'Đêm Nhạc Acoustic Mùa Thu 2026', 'dem-nhac-acoustic-mua-thu-2026', 'Đêm nhạc acoustic ấm cúng đã diễn ra thành công tốt đẹp.', 'Chương trình ca nhạc gây quỹ học bổng sinh viên nghèo vượt khó.', 'Hội trường Tòa nhà A - TDTU', '19 Nguyễn Hữu Thọ, Phường Tân Phong, Quận 7, TP.HCM', DATE_SUB(NOW(), INTERVAL 10 DAY), DATE_SUB(NOW(), INTERVAL 10 DAY) + INTERVAL 3 HOUR, 'COMPLETED', 'Sự kiện đã kết thúc.', NULL, NULL),
(5, 6, 3, 'Giải Chạy TDTU Marathon 2026 (Đã Hủy Do Bão)', 'giai-chay-tdtu-marathon-2026-da-huy-do-bao', 'Giải chạy bán marathon thường niên vòng quanh khu đô thị Phú Mỹ Hưng.', 'Sự kiện buộc phải hủy vì điều kiện thời tiết bão lũ nguy hiểm theo chỉ đạo.', 'Khuôn viên Đại học Tôn Đức Thắng', '19 Nguyễn Hữu Thọ, Phường Tân Phong, Quận 7, TP.HCM', DATE_SUB(NOW(), INTERVAL 5 DAY), DATE_SUB(NOW(), INTERVAL 5 DAY) + INTERVAL 5 HOUR, 'CANCELLED', 'Hoàn tiền 100% cho toàn bộ vận động viên đăng ký.', 'Thời tiết mưa bão ngập lụt nguy hiểm đến an toàn người tham gia', DATE_SUB(NOW(), INTERVAL 7 DAY));

-- Khu vực cho Sự kiện 1
INSERT INTO `event_zones` (`id`, `event_id`, `name`, `zone_type`, `total_capacity`, `grid_rows`, `grid_cols`) VALUES
(1, 1, 'Khán đài A', 'SEATED', 30, 4, 8),
(2, 1, 'Khu Fanzone Đứng', 'STANDING', 500, NULL, NULL),
(3, 2, 'Hội trường Trung tâm', 'SEATED', 30, 3, 10);

-- Sinh ghế cho Khán đài A (Sự kiện 1: 4 hàng A..D x 8 cột, D04 và D05 bôi đen làm lối đi)
INSERT INTO `seats` (`zone_id`, `row_index`, `col_index`, `row_code`, `seat_number`, `seat_code`, `is_disabled`, `seat_tier`) VALUES
(1, 0, 0, 'A', 1, 'A01', 0, 'VIP'), (1, 0, 1, 'A', 2, 'A02', 0, 'VIP'), (1, 0, 2, 'A', 3, 'A03', 0, 'VIP'), (1, 0, 3, 'A', 4, 'A04', 0, 'VIP'),
(1, 0, 4, 'A', 5, 'A05', 0, 'VIP'), (1, 0, 5, 'A', 6, 'A06', 0, 'VIP'), (1, 0, 6, 'A', 7, 'A07', 0, 'VIP'), (1, 0, 7, 'A', 8, 'A08', 0, 'VIP'),
(1, 1, 0, 'B', 1, 'B01', 0, 'VIP'), (1, 1, 1, 'B', 2, 'B02', 0, 'VIP'), (1, 1, 2, 'B', 3, 'B03', 0, 'VIP'), (1, 1, 3, 'B', 4, 'B04', 0, 'VIP'),
(1, 1, 4, 'B', 5, 'B05', 0, 'VIP'), (1, 1, 5, 'B', 6, 'B06', 0, 'VIP'), (1, 1, 6, 'B', 7, 'B07', 0, 'VIP'), (1, 1, 7, 'B', 8, 'B08', 0, 'VIP'),
(1, 2, 0, 'C', 1, 'C01', 0, 'STANDARD'), (1, 2, 1, 'C', 2, 'C02', 0, 'STANDARD'), (1, 2, 2, 'C', 3, 'C03', 0, 'STANDARD'), (1, 2, 3, 'C', 4, 'C04', 0, 'STANDARD'),
(1, 2, 4, 'C', 5, 'C05', 0, 'STANDARD'), (1, 2, 5, 'C', 6, 'C06', 0, 'STANDARD'), (1, 2, 6, 'C', 7, 'C07', 0, 'STANDARD'), (1, 2, 7, 'C', 8, 'C08', 0, 'STANDARD'),
(1, 3, 0, 'D', 1, 'D01', 0, 'STANDARD'), (1, 3, 1, 'D', 2, 'D02', 0, 'STANDARD'), (1, 3, 2, 'D', 3, 'D03', 0, 'STANDARD'),
(1, 3, 3, 'D', 4, 'D04', 1, 'STANDARD'), (1, 3, 4, 'D', 5, 'D05', 1, 'STANDARD'), -- Lối đi
(1, 3, 5, 'D', 6, 'D06', 0, 'STANDARD'), (1, 3, 6, 'D', 7, 'D07', 0, 'STANDARD'), (1, 3, 7, 'D', 8, 'D08', 0, 'STANDARD');

-- Sinh ghế cho Hội trường Trung tâm (Sự kiện 2: 3 hàng A..C x 10 cột = 30 ghế)
INSERT INTO `seats` (`zone_id`, `row_index`, `col_index`, `row_code`, `seat_number`, `seat_code`, `is_disabled`, `seat_tier`) VALUES
(3, 0, 0, 'A', 1, 'A01', 0, 'STUDENT'), (3, 0, 1, 'A', 2, 'A02', 0, 'STUDENT'), (3, 0, 2, 'A', 3, 'A03', 0, 'STUDENT'), (3, 0, 3, 'A', 4, 'A04', 0, 'STUDENT'), (3, 0, 4, 'A', 5, 'A05', 0, 'STUDENT'),
(3, 0, 5, 'A', 6, 'A06', 0, 'STUDENT'), (3, 0, 6, 'A', 7, 'A07', 0, 'STUDENT'), (3, 0, 7, 'A', 8, 'A08', 0, 'STUDENT'), (3, 0, 8, 'A', 9, 'A09', 0, 'STUDENT'), (3, 0, 9, 'A', 10, 'A10', 0, 'STUDENT'),
(3, 1, 0, 'B', 1, 'B01', 0, 'STANDARD'), (3, 1, 1, 'B', 2, 'B02', 0, 'STANDARD'), (3, 1, 2, 'B', 3, 'B03', 0, 'STANDARD'), (3, 1, 3, 'B', 4, 'B04', 0, 'STANDARD'), (3, 1, 4, 'B', 5, 'B05', 0, 'STANDARD'),
(3, 1, 5, 'B', 6, 'B06', 0, 'STANDARD'), (3, 1, 6, 'B', 7, 'B07', 0, 'STANDARD'), (3, 1, 7, 'B', 8, 'B08', 0, 'STANDARD'), (3, 1, 8, 'B', 9, 'B09', 0, 'STANDARD'), (3, 1, 9, 'B', 10, 'B10', 0, 'STANDARD'),
(3, 2, 0, 'C', 1, 'C01', 0, 'STANDARD'), (3, 2, 1, 'C', 2, 'C02', 0, 'STANDARD'), (3, 2, 2, 'C', 3, 'C03', 0, 'STANDARD'), (3, 2, 3, 'C', 4, 'C04', 0, 'STANDARD'), (3, 2, 4, 'C', 5, 'C05', 0, 'STANDARD'),
(3, 2, 5, 'C', 6, 'C06', 0, 'STANDARD'), (3, 2, 6, 'C', 7, 'C07', 0, 'STANDARD'), (3, 2, 7, 'C', 8, 'C08', 0, 'STANDARD'), (3, 2, 8, 'C', 9, 'C09', 0, 'STANDARD'), (3, 2, 9, 'C', 10, 'C10', 0, 'STANDARD');

-- Các hạng vé (Sự kiện 1: Khán đài A có 16 ghế VIP + 14 ghế Thường; Khu Fanzone đứng có 300 vé Thường + 200 vé SV)
INSERT INTO `ticket_types` (`id`, `event_id`, `zone_id`, `name`, `description`, `total_quantity`, `max_per_order`) VALUES
(1, 1, 1, 'Vé VIP', 'Ghế ngồi hàng A-B tầm nhìn trực diện sân khấu', 16, 4),
(2, 1, 1, 'Vé Ghế Thường', 'Ghế ngồi tiêu chuẩn hàng C-D Khán đài A', 14, 4),
(3, 1, 2, 'Vé Đứng Fanzone', 'Vé khu vực đứng tự do quanh sân khấu', 300, 4),
(4, 1, 2, 'Vé Đứng Sinh Viên', 'Vé ưu đãi dành cho sinh viên', 200, 4),
(5, 2, 3, 'Vé Tham dự Tiêu chuẩn', 'Bao gồm tài liệu hội thảo và teabreak', 20, 4),
(6, 2, 3, 'Vé Sinh viên TDTU', 'Vé ưu đãi dành cho sinh viên', 10, 2);

-- Bảng giá vé động Early Bird & Regular
INSERT INTO `ticket_pricing_rules` (`ticket_type_id`, `rule_name`, `price`, `start_time`, `end_time`) VALUES
(1, 'Early Bird', 450000.00, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_ADD(NOW(), INTERVAL 10 DAY)),
(1, 'Regular', 600000.00, DATE_ADD(NOW(), INTERVAL 10 DAY), DATE_ADD(NOW(), INTERVAL 30 DAY)),
(2, 'Early Bird', 300000.00, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_ADD(NOW(), INTERVAL 10 DAY)),
(2, 'Regular', 400000.00, DATE_ADD(NOW(), INTERVAL 10 DAY), DATE_ADD(NOW(), INTERVAL 30 DAY)),
(3, 'Early Bird', 200000.00, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_ADD(NOW(), INTERVAL 10 DAY)),
(3, 'Regular', 300000.00, DATE_ADD(NOW(), INTERVAL 10 DAY), DATE_ADD(NOW(), INTERVAL 30 DAY)),
(4, 'Early Bird', 120000.00, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_ADD(NOW(), INTERVAL 10 DAY)),
(4, 'Regular', 180000.00, DATE_ADD(NOW(), INTERVAL 10 DAY), DATE_ADD(NOW(), INTERVAL 30 DAY)),
(5, 'Early Bird', 150000.00, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_ADD(NOW(), INTERVAL 10 DAY)),
(5, 'Regular', 250000.00, DATE_ADD(NOW(), INTERVAL 10 DAY), DATE_ADD(NOW(), INTERVAL 20 DAY)),
(6, 'Early Bird', 50000.00, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_ADD(NOW(), INTERVAL 10 DAY)),
(6, 'Regular', 90000.00, DATE_ADD(NOW(), INTERVAL 10 DAY), DATE_ADD(NOW(), INTERVAL 20 DAY));


-- ==============================================================================
-- 3. PAYMENT SERVICE DATABASE
-- Quản lý: Giao dịch thanh toán (VNPay Sandbox), Lịch sử hoàn tiền, Idempotency
-- ==============================================================================
CREATE DATABASE IF NOT EXISTS `payment_db` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `payment_db`;

DROP TABLE IF EXISTS `idempotency_records`;
DROP TABLE IF EXISTS `payment_refunds`;
DROP TABLE IF EXISTS `payments`;

-- Bảng thanh toán
CREATE TABLE `payments` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `payment_code` VARCHAR(64) NOT NULL COMMENT 'PAY-YYYYMMDD-XXXX',
    `booking_id` BIGINT UNSIGNED NOT NULL COMMENT 'Tham chiếu logic sang Booking Service',
    `customer_id` BIGINT UNSIGNED NOT NULL COMMENT 'Tham chiếu logic sang Identity Service',
    `amount` DECIMAL(12, 2) NOT NULL,
    `currency` VARCHAR(10) NOT NULL DEFAULT 'VND',
    `payment_method` ENUM('VNPAY_SANDBOX', 'MOCK_GATEWAY') NOT NULL DEFAULT 'VNPAY_SANDBOX',
    `status` ENUM('PENDING', 'SUCCESS', 'FAILED', 'CANCELLED', 'EXPIRED') NOT NULL DEFAULT 'PENDING',
    `gateway_transaction_no` VARCHAR(100) DEFAULT NULL,
    `gateway_response_raw` JSON DEFAULT NULL,
    `idempotency_key` VARCHAR(128) NOT NULL,
    `paid_at` DATETIME DEFAULT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_payment_code` (`payment_code`),
    UNIQUE KEY `uk_idempotency_key` (`idempotency_key`),
    KEY `idx_payment_booking` (`booking_id`),
    KEY `idx_payment_customer` (`customer_id`)
) ENGINE=InnoDB;

-- Bảng hoàn tiền
CREATE TABLE `payment_refunds` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `payment_id` BIGINT UNSIGNED NOT NULL,
    `booking_id` BIGINT UNSIGNED NOT NULL,
    `refund_amount` DECIMAL(12, 2) NOT NULL,
    `reason` VARCHAR(255) NOT NULL,
    `status` ENUM('PENDING', 'PROCESSING', 'SUCCESS', 'FAILED') NOT NULL DEFAULT 'PENDING',
    `gateway_refund_id` VARCHAR(100) DEFAULT NULL,
    `error_details` TEXT DEFAULT NULL,
    `processed_at` DATETIME DEFAULT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_refund_payment` (`payment_id`),
    CONSTRAINT `fk_refund_payment` FOREIGN KEY (`payment_id`) REFERENCES `payments` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Bảng chống trùng lặp giao dịch (Idempotency)
CREATE TABLE `idempotency_records` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `idempotency_key` VARCHAR(128) NOT NULL,
    `handler_name` VARCHAR(100) NOT NULL,
    `request_hash` VARCHAR(64) NOT NULL,
    `response_body` JSON DEFAULT NULL,
    `status` ENUM('IN_PROGRESS', 'COMPLETED', 'FAILED') NOT NULL DEFAULT 'IN_PROGRESS',
    `expires_at` DATETIME NOT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_idempotency_record` (`idempotency_key`),
    KEY `idx_idempotency_expires` (`expires_at`)
) ENGINE=InnoDB;

-- ==============================================================================
-- DỮ LIỆU TEST MẪU (SEED DATA) CHO PAYMENT SERVICE
-- ==============================================================================
INSERT INTO `payments` (`id`, `payment_code`, `booking_id`, `customer_id`, `amount`, `currency`, `payment_method`, `status`, `gateway_transaction_no`, `idempotency_key`, `paid_at`) VALUES
(1, 'PAY-20270501-8931', 101, 3, 650000.00, 'VND', 'VNPAY_SANDBOX', 'SUCCESS', '14592031', 'seed-idem-key-pay-101', DATE_SUB(NOW(), INTERVAL 2 DAY)),
(2, 'PAY-20270502-4412', 102, 3, 300000.00, 'VND', 'VNPAY_SANDBOX', 'PENDING', NULL, 'seed-idem-key-pay-102', NULL),
(3, 'PAY-20270503-7721', 103, 4, 450000.00, 'VND', 'VNPAY_SANDBOX', 'SUCCESS', '14592033', 'seed-idem-key-pay-103', DATE_SUB(NOW(), INTERVAL 1 DAY)),
(4, 'PAY-20270504-1189', 104, 3, 300000.00, 'VND', 'VNPAY_SANDBOX', 'CANCELLED', '14592034', 'seed-idem-key-pay-104', DATE_SUB(NOW(), INTERVAL 3 DAY)),
(5, 'PAY-20270505-5542', 105, 5, 50000.00, 'VND', 'VNPAY_SANDBOX', 'SUCCESS', '14592035', 'seed-idem-key-pay-105', DATE_SUB(NOW(), INTERVAL 12 HOUR)),
(6, 'PAY-20270506-9910', 106, 4, 300000.00, 'VND', 'VNPAY_SANDBOX', 'EXPIRED', NULL, 'seed-idem-key-pay-106', NULL),
(7, 'PAY-20270428-3107', 107, 5, 360000.00, 'VND', 'VNPAY_SANDBOX', 'SUCCESS', '14592037', 'seed-idem-key-pay-107', DATE_SUB(NOW(), INTERVAL 5 DAY)),
(8, 'PAY-20270429-3108', 108, 4, 750000.00, 'VND', 'VNPAY_SANDBOX', 'SUCCESS', '14592038', 'seed-idem-key-pay-108', DATE_SUB(NOW(), INTERVAL 4 DAY)),
(9, 'PAY-20270430-3109', 109, 3, 800000.00, 'VND', 'VNPAY_SANDBOX', 'SUCCESS', '14592039', 'seed-idem-key-pay-109', DATE_SUB(NOW(), INTERVAL 3 DAY)),
(10, 'PAY-20270506-3110', 110, 5, 540000.00, 'VND', 'VNPAY_SANDBOX', 'SUCCESS', '14592040', 'seed-idem-key-pay-110', NOW()),
(11, 'PAY-20270430-3111', 111, 3, 300000.00, 'VND', 'VNPAY_SANDBOX', 'SUCCESS', '14592041', 'seed-idem-key-pay-111', DATE_SUB(NOW(), INTERVAL 3 DAY)),
(12, 'PAY-20270503-3112', 112, 4, 200000.00, 'VND', 'VNPAY_SANDBOX', 'SUCCESS', '14592042', 'seed-idem-key-pay-112', DATE_SUB(NOW(), INTERVAL 1 DAY));

INSERT INTO `payment_refunds` (`id`, `payment_id`, `booking_id`, `refund_amount`, `reason`, `status`, `gateway_refund_id`, `processed_at`) VALUES
(1, 4, 104, 300000.00, 'Khách hàng yêu cầu hủy vé ghế C02 theo chính sách sự kiện.', 'SUCCESS', 'VNP-REF-20270504-9901', DATE_SUB(NOW(), INTERVAL 3 DAY));

INSERT INTO `idempotency_records` (`id`, `idempotency_key`, `handler_name`, `request_hash`, `response_body`, `status`, `expires_at`) VALUES
(1, 'seed-idem-key-pay-101', 'create_payment_session', 'a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2', '{"payment_id": 1, "payment_code": "PAY-20270501-8931", "amount": 650000.0}', 'COMPLETED', DATE_ADD(NOW(), INTERVAL 7 DAY)),
(2, 'vnpay_ipn:PAY-20270501-8931', 'vnpay_ipn_webhook', 'b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3', '{"RspCode": "00", "Message": "Confirm Success"}', 'COMPLETED', DATE_ADD(NOW(), INTERVAL 7 DAY)),
(3, 'seed-idem-key-pay-103', 'create_payment_session', 'c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4', '{"payment_id": 3, "payment_code": "PAY-20270503-7721", "amount": 450000.0}', 'COMPLETED', DATE_ADD(NOW(), INTERVAL 7 DAY)),
(4, 'seed-idem-key-pay-105', 'create_payment_session', 'd4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5', '{"payment_id": 5, "payment_code": "PAY-20270505-5542", "amount": 50000.0}', 'COMPLETED', DATE_ADD(NOW(), INTERVAL 7 DAY));


-- ==============================================================================
-- 4. BOOKING SERVICE DATABASE (Chuẩn mô hình Booking Service Port 8003)
-- ==============================================================================
CREATE DATABASE IF NOT EXISTS `booking_db` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `booking_db`;

DROP TABLE IF EXISTS `seat_reservations`;
DROP TABLE IF EXISTS `booking_items`;
DROP TABLE IF EXISTS `ticket_inventory`;
DROP TABLE IF EXISTS `bookings`;

CREATE TABLE `bookings` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `user_id` VARCHAR(50) NOT NULL,
    `event_id` VARCHAR(50) NOT NULL,
    `status` VARCHAR(20) NOT NULL DEFAULT 'PENDING_PAYMENT' COMMENT 'PENDING_PAYMENT, CONFIRMED, CANCELLED, EXPIRED',
    `total_amount` DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
    `created_at` DATETIME NOT NULL,
    `expires_at` DATETIME NOT NULL COMMENT 'Hết hạn giữ chỗ sau 10 phút',
    PRIMARY KEY (`id`),
    KEY `idx_booking_user` (`user_id`),
    KEY `idx_booking_event` (`event_id`)
) ENGINE=InnoDB;

CREATE TABLE `booking_items` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `booking_id` INT NOT NULL,
    `ticket_type_id` VARCHAR(50) NOT NULL,
    `seat_id` VARCHAR(50) DEFAULT NULL COMMENT 'Ghế ngồi: có mã ghế; Vé đứng: để trống',
    `quantity` INT NOT NULL DEFAULT 1,
    `unit_price` DECIMAL(12, 2) NOT NULL,
    PRIMARY KEY (`id`),
    KEY `idx_item_booking` (`booking_id`),
    CONSTRAINT `ck_item_qty_positive` CHECK (`quantity` > 0),
    CONSTRAINT `fk_booking_items_booking` FOREIGN KEY (`booking_id`) REFERENCES `bookings` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE `seat_reservations` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `event_id` VARCHAR(50) NOT NULL,
    `seat_id` VARCHAR(50) NOT NULL,
    `booking_id` INT NOT NULL,
    `status` VARCHAR(10) NOT NULL DEFAULT 'HELD' COMMENT 'HELD, SOLD, RELEASED',
    `active_seat_key` VARCHAR(110) GENERATED ALWAYS AS (IF(`status` IN ('HELD','SOLD'), CONCAT(`event_id`, ':', `seat_id`), NULL)) STORED,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_active_seat_key` (`active_seat_key`),
    KEY `idx_res_event` (`event_id`),
    KEY `idx_res_booking` (`booking_id`),
    CONSTRAINT `fk_seat_res_booking` FOREIGN KEY (`booking_id`) REFERENCES `bookings` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE `ticket_inventory` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `event_id` VARCHAR(50) NOT NULL,
    `ticket_type_id` VARCHAR(50) NOT NULL,
    `total_quantity` INT NOT NULL,
    `held_quantity` INT NOT NULL DEFAULT 0,
    `sold_quantity` INT NOT NULL DEFAULT 0,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_inventory_event_type` (`event_id`, `ticket_type_id`),
    CONSTRAINT `ck_inv_non_negative` CHECK (`held_quantity` >= 0 AND `sold_quantity` >= 0),
    CONSTRAINT `ck_inv_no_oversell` CHECK (`held_quantity` + `sold_quantity` <= `total_quantity`)
) ENGINE=InnoDB;

-- Dữ liệu mẫu (Seed Data) cho Booking Service
INSERT INTO `bookings` (`id`, `user_id`, `event_id`, `status`, `total_amount`, `created_at`, `expires_at`) VALUES
(101, '3', '1', 'CONFIRMED', 650000.00, DATE_SUB(NOW(), INTERVAL 2 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY) + INTERVAL 10 MINUTE),
(102, '3', '1', 'PENDING_PAYMENT', 300000.00, NOW(), DATE_ADD(NOW(), INTERVAL 10 MINUTE)),
(103, '4', '1', 'CONFIRMED', 450000.00, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 10 MINUTE),
(104, '3', '1', 'CANCELLED', 300000.00, DATE_SUB(NOW(), INTERVAL 3 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY) + INTERVAL 10 MINUTE),
(105, '5', '2', 'CONFIRMED', 50000.00, DATE_SUB(NOW(), INTERVAL 12 HOUR), DATE_SUB(NOW(), INTERVAL 12 HOUR) + INTERVAL 10 MINUTE),
(106, '4', '1', 'EXPIRED', 300000.00, DATE_SUB(NOW(), INTERVAL 1 HOUR), DATE_SUB(NOW(), INTERVAL 50 MINUTE)),
(107, '5', '1', 'CONFIRMED', 360000.00, DATE_SUB(NOW(), INTERVAL 5 DAY), DATE_SUB(NOW(), INTERVAL 5 DAY) + INTERVAL 10 MINUTE),
(108, '4', '1', 'CONFIRMED', 750000.00, DATE_SUB(NOW(), INTERVAL 4 DAY), DATE_SUB(NOW(), INTERVAL 4 DAY) + INTERVAL 10 MINUTE),
(109, '3', '1', 'CONFIRMED', 800000.00, DATE_SUB(NOW(), INTERVAL 3 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY) + INTERVAL 10 MINUTE),
(110, '5', '1', 'CONFIRMED', 540000.00, NOW(), DATE_ADD(NOW(), INTERVAL 10 MINUTE)),
(111, '3', '2', 'CONFIRMED', 300000.00, DATE_SUB(NOW(), INTERVAL 3 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY) + INTERVAL 10 MINUTE),
(112, '4', '2', 'CONFIRMED', 200000.00, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY) + INTERVAL 10 MINUTE);

INSERT INTO `booking_items` (`id`, `booking_id`, `ticket_type_id`, `seat_id`, `quantity`, `unit_price`) VALUES
(1, 101, '1', 'A01', 1, 450000.00),
(2, 101, '3', NULL, 1, 200000.00),
(3, 102, '2', 'C01', 1, 300000.00),
(4, 103, '1', 'B01', 1, 450000.00),
(5, 104, '2', 'C02', 1, 300000.00),
(6, 105, '6', 'A01', 1, 50000.00),
(7, 106, '2', 'C03', 1, 300000.00),
(8, 107, '4', NULL, 3, 120000.00),
(9, 108, '1', 'A02', 1, 450000.00),
(10, 108, '2', 'C04', 1, 300000.00),
(11, 109, '3', NULL, 4, 200000.00),
(12, 110, '2', 'C05', 1, 300000.00),
(13, 110, '4', NULL, 2, 120000.00),
(14, 111, '5', 'B01', 1, 150000.00),
(15, 111, '5', 'B02', 1, 150000.00),
(16, 112, '6', 'A02', 1, 50000.00),
(17, 112, '5', 'B03', 1, 150000.00);

INSERT INTO `seat_reservations` (`id`, `event_id`, `seat_id`, `booking_id`, `status`) VALUES
(1, '1', 'A01', 101, 'SOLD'),
(2, '1', 'C01', 102, 'HELD'),
(3, '1', 'B01', 103, 'SOLD'),
(4, '1', 'C02', 104, 'RELEASED'),
(5, '2', 'A01', 105, 'SOLD'),
(6, '1', 'C03', 106, 'RELEASED'),
(7, '1', 'A02', 108, 'SOLD'),
(8, '1', 'C04', 108, 'SOLD'),
(9, '1', 'C05', 110, 'SOLD'),
(10, '2', 'B01', 111, 'SOLD'),
(11, '2', 'B02', 111, 'SOLD'),
(12, '2', 'A02', 112, 'SOLD'),
(13, '2', 'B03', 112, 'SOLD');

INSERT INTO `ticket_inventory` (`id`, `event_id`, `ticket_type_id`, `total_quantity`, `held_quantity`, `sold_quantity`) VALUES
(1, '1', '1', 16, 0, 3), -- Ghế A01, A02, B01 đã bán
(2, '1', '2', 14, 1, 2), -- Ghế C01 đang giữ chỗ 10p; C04, C05 đã bán
(3, '1', '3', 300, 0, 5), -- 5 vé Fanzone đứng đã bán
(4, '1', '4', 200, 0, 5), -- 5 vé Đứng Sinh viên đã bán
(5, '2', '5', 20, 0, 3), -- 3 vé Tiêu chuẩn Hội thảo đã bán
(6, '2', '6', 10, 0, 2); -- 2 vé SV Hội thảo đã bán


-- ==============================================================================
-- 5. TICKET / CHECK-IN SERVICE DATABASE (Đồng bộ chuẩn Ticket Service Port 8005)
-- ==============================================================================
CREATE DATABASE IF NOT EXISTS `ticket_db` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `ticket_db`;

DROP TABLE IF EXISTS `checkin_logs`;
DROP TABLE IF EXISTS `ticket_transfers`;
DROP TABLE IF EXISTS `tickets`;

CREATE TABLE `tickets` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `ticket_code` VARCHAR(40) NOT NULL,
    `booking_id` INT NOT NULL,
    `ticket_index` INT NOT NULL DEFAULT 1,
    `event_id` VARCHAR(50) NOT NULL,
    `ticket_type_id` VARCHAR(50) NOT NULL,
    `seat_id` VARCHAR(50) DEFAULT NULL COMMENT 'Ghế ngồi: có mã ghế; Vé đứng: NULL',
    `owner_user_id` VARCHAR(50) NOT NULL,
    `owner_name` VARCHAR(100) NOT NULL,
    `status` VARCHAR(20) NOT NULL DEFAULT 'ISSUED' COMMENT 'ISSUED, CHECKED_IN, CANCELLED',
    `qr_version` INT NOT NULL DEFAULT 1,
    `issued_at` DATETIME NOT NULL,
    `checked_in_at` DATETIME DEFAULT NULL,
    `checked_in_by` VARCHAR(50) DEFAULT NULL,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_ticket_code` (`ticket_code`),
    UNIQUE KEY `uq_ticket_booking_index` (`booking_id`, `ticket_index`),
    KEY `idx_ticket_owner` (`owner_user_id`),
    KEY `idx_ticket_event` (`event_id`)
) ENGINE=InnoDB;

CREATE TABLE `checkin_logs` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `ticket_id` INT DEFAULT NULL,
    `ticket_code` VARCHAR(60) DEFAULT NULL,
    `event_id` VARCHAR(50) DEFAULT NULL,
    `staff_id` VARCHAR(50) NOT NULL,
    `result` VARCHAR(30) NOT NULL,
    `scanned_at` DATETIME NOT NULL,
    PRIMARY KEY (`id`),
    KEY `idx_scan_ticket` (`ticket_id`),
    KEY `idx_scan_event` (`event_id`)
) ENGINE=InnoDB;

CREATE TABLE `ticket_transfers` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `ticket_id` INT NOT NULL,
    `from_user_id` VARCHAR(50) NOT NULL,
    `to_user_id` VARCHAR(50) NOT NULL,
    `to_owner_name` VARCHAR(100) NOT NULL,
    `transferred_at` DATETIME NOT NULL,
    PRIMARY KEY (`id`),
    KEY `idx_transfer_ticket` (`ticket_id`)
) ENGINE=InnoDB;

-- Dữ liệu mẫu (Seed Data) chuẩn chữ ký QR HMAC-SHA256 cho Ticket Service
INSERT INTO `tickets` (`id`, `ticket_code`, `booking_id`, `ticket_index`, `event_id`, `ticket_type_id`, `seat_id`, `owner_user_id`, `owner_name`, `status`, `qr_version`, `issued_at`, `checked_in_at`, `checked_in_by`) VALUES
(1, 'TK-2027-AN-VIP01', 101, 1, '1', '1', 'A01', '3', 'Nguyễn Văn An', 'ISSUED', 1, DATE_SUB(NOW(), INTERVAL 2 DAY), NULL, NULL),
(2, 'TK-2027-AN-FAN01', 101, 2, '1', '3', NULL, '3', 'Nguyễn Văn An', 'CHECKED_IN', 1, DATE_SUB(NOW(), INTERVAL 2 DAY), DATE_SUB(NOW(), INTERVAL 1 HOUR), '7'),
(3, 'TK-2027-BICH-VIP02', 103, 1, '1', '1', 'B01', '4', 'Trần Thị Bích', 'ISSUED', 2, DATE_SUB(NOW(), INTERVAL 1 DAY), NULL, NULL),
(4, 'TK-2027-AN-CANCEL', 104, 1, '1', '2', 'C02', '3', 'Nguyễn Văn An', 'CANCELLED', 1, DATE_SUB(NOW(), INTERVAL 3 DAY), NULL, NULL),
(5, 'TK-2027-NAM-STU01', 105, 1, '2', '6', 'A01', '5', 'Lê Hoàng Nam (Sinh viên TDTU)', 'CHECKED_IN', 1, DATE_SUB(NOW(), INTERVAL 12 HOUR), DATE_SUB(NOW(), INTERVAL 2 HOUR), '8'),
(6, 'TK-2027-NAM-STU02', 107, 1, '1', '4', NULL, '5', 'Lê Hoàng Nam (Sinh viên TDTU)', 'CHECKED_IN', 1, DATE_SUB(NOW(), INTERVAL 5 DAY), DATE_SUB(NOW(), INTERVAL 3 HOUR), '7'),
(7, 'TK-2027-NAM-STU03', 107, 2, '1', '4', NULL, '5', 'Lê Hoàng Nam (Sinh viên TDTU)', 'ISSUED', 1, DATE_SUB(NOW(), INTERVAL 5 DAY), NULL, NULL),
(8, 'TK-2027-NAM-STU04', 107, 3, '1', '4', NULL, '5', 'Lê Hoàng Nam (Sinh viên TDTU)', 'ISSUED', 1, DATE_SUB(NOW(), INTERVAL 5 DAY), NULL, NULL),
(9, 'TK-2027-BICH-VIP03', 108, 1, '1', '1', 'A02', '4', 'Trần Thị Bích', 'CHECKED_IN', 1, DATE_SUB(NOW(), INTERVAL 4 DAY), DATE_SUB(NOW(), INTERVAL 2 HOUR), '7'),
(10, 'TK-2027-BICH-STD01', 108, 2, '1', '2', 'C04', '4', 'Trần Thị Bích', 'ISSUED', 1, DATE_SUB(NOW(), INTERVAL 4 DAY), NULL, NULL),
(11, 'TK-2027-AN-FAN02', 109, 1, '1', '3', NULL, '3', 'Nguyễn Văn An', 'CHECKED_IN', 1, DATE_SUB(NOW(), INTERVAL 3 DAY), DATE_SUB(NOW(), INTERVAL 90 MINUTE), '8'),
(12, 'TK-2027-AN-FAN03', 109, 2, '1', '3', NULL, '3', 'Nguyễn Văn An', 'ISSUED', 1, DATE_SUB(NOW(), INTERVAL 3 DAY), NULL, NULL),
(13, 'TK-2027-AN-FAN04', 109, 3, '1', '3', NULL, '3', 'Nguyễn Văn An', 'ISSUED', 1, DATE_SUB(NOW(), INTERVAL 3 DAY), NULL, NULL),
(14, 'TK-2027-AN-FAN05', 109, 4, '1', '3', NULL, '3', 'Nguyễn Văn An', 'ISSUED', 1, DATE_SUB(NOW(), INTERVAL 3 DAY), NULL, NULL),
(15, 'TK-2027-NAM-STD02', 110, 1, '1', '2', 'C05', '5', 'Lê Hoàng Nam (Sinh viên TDTU)', 'ISSUED', 1, NOW(), NULL, NULL),
(16, 'TK-2027-NAM-STU05', 110, 2, '1', '4', NULL, '5', 'Lê Hoàng Nam (Sinh viên TDTU)', 'ISSUED', 1, NOW(), NULL, NULL),
(17, 'TK-2027-NAM-STU06', 110, 3, '1', '4', NULL, '5', 'Lê Hoàng Nam (Sinh viên TDTU)', 'ISSUED', 1, NOW(), NULL, NULL),
(18, 'TK-2027-AN-AI01', 111, 1, '2', '5', 'B01', '3', 'Nguyễn Văn An', 'CHECKED_IN', 1, DATE_SUB(NOW(), INTERVAL 3 DAY), DATE_SUB(NOW(), INTERVAL 40 MINUTE), '8'),
(19, 'TK-2027-AN-AI02', 111, 2, '2', '5', 'B02', '3', 'Nguyễn Văn An', 'ISSUED', 1, DATE_SUB(NOW(), INTERVAL 3 DAY), NULL, NULL),
(20, 'TK-2027-BICH-AI01', 112, 1, '2', '6', 'A02', '4', 'Trần Thị Bích', 'ISSUED', 1, DATE_SUB(NOW(), INTERVAL 1 DAY), NULL, NULL),
(21, 'TK-2027-BICH-AI02', 112, 2, '2', '5', 'B03', '4', 'Trần Thị Bích', 'ISSUED', 1, DATE_SUB(NOW(), INTERVAL 1 DAY), NULL, NULL);

INSERT INTO `ticket_transfers` (`id`, `ticket_id`, `from_user_id`, `to_user_id`, `to_owner_name`, `transferred_at`) VALUES
(1, 3, '5', '4', 'Trần Thị Bích', DATE_SUB(NOW(), INTERVAL 4 HOUR));

INSERT INTO `checkin_logs` (`id`, `ticket_id`, `ticket_code`, `event_id`, `staff_id`, `result`, `scanned_at`) VALUES
(1, 2, 'TK-2027-AN-FAN01', '1', '7', 'SUCCESS', DATE_SUB(NOW(), INTERVAL 1 HOUR)),
(2, 2, 'TK-2027-AN-FAN01', '1', '8', 'ALREADY_CHECKED_IN', DATE_SUB(NOW(), INTERVAL 50 MINUTE)),
(3, 4, 'TK-2027-AN-CANCEL', '1', '7', 'CANCELLED', DATE_SUB(NOW(), INTERVAL 30 MINUTE)),
(4, 6, 'TK-2027-NAM-STU02', '1', '7', 'SUCCESS', DATE_SUB(NOW(), INTERVAL 3 HOUR)),
(5, 9, 'TK-2027-BICH-VIP03', '1', '7', 'SUCCESS', DATE_SUB(NOW(), INTERVAL 2 HOUR)),
(6, 11, 'TK-2027-AN-FAN02', '1', '8', 'SUCCESS', DATE_SUB(NOW(), INTERVAL 90 MINUTE)),
(7, 5, 'TK-2027-NAM-STU01', '2', '8', 'SUCCESS', DATE_SUB(NOW(), INTERVAL 2 HOUR)),
(8, 18, 'TK-2027-AN-AI01', '2', '8', 'SUCCESS', DATE_SUB(NOW(), INTERVAL 40 MINUTE));


-- ==============================================================================
-- 6. NOTIFICATION SERVICE DATABASE
-- ==============================================================================
CREATE DATABASE IF NOT EXISTS `notification_db` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `notification_db`;

DROP TABLE IF EXISTS `notifications`;
DROP TABLE IF EXISTS `notification_templates`;

CREATE TABLE `notification_templates` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `template_code` VARCHAR(50) NOT NULL,
    `channel` VARCHAR(10) NOT NULL DEFAULT 'EMAIL',
    `subject_template` VARCHAR(255) NOT NULL,
    `body_template` LONGTEXT NOT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_template_code_channel` (`template_code`, `channel`)
) ENGINE=InnoDB;

CREATE TABLE `notifications` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `dedupe_key` VARCHAR(120) DEFAULT NULL,
    `recipient_user_id` VARCHAR(50) DEFAULT NULL,
    `recipient_destination` VARCHAR(191) NOT NULL,
    `channel` VARCHAR(10) NOT NULL DEFAULT 'EMAIL',
    `template_code` VARCHAR(50) NOT NULL,
    `rendered_subject` VARCHAR(255) NOT NULL,
    `rendered_content` LONGTEXT NOT NULL,
    `attachment_name` VARCHAR(120) DEFAULT NULL,
    `attachment_content` LONGTEXT DEFAULT NULL,
    `event_reference_id` VARCHAR(50) DEFAULT NULL,
    `status` VARCHAR(15) NOT NULL DEFAULT 'PENDING' COMMENT 'PENDING, PROCESSING, SENT, FAILED',
    `retry_count` INT NOT NULL DEFAULT 0,
    `next_retry_at` DATETIME DEFAULT NULL,
    `error_log` TEXT DEFAULT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `sent_at` DATETIME DEFAULT NULL,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_noti_dedupe_key` (`dedupe_key`),
    KEY `idx_noti_status_next_retry` (`status`, `next_retry_at`),
    KEY `idx_noti_recipient` (`recipient_user_id`)
) ENGINE=InnoDB;

-- Dữ liệu mẫu (Seed Data) cho Notification Service (Mẫu Email & Lịch sử thông báo đã gửi)
INSERT INTO `notification_templates` (`id`, `template_code`, `channel`, `subject_template`, `body_template`) VALUES
(1, 'BOOKING_HELD', 'EMAIL', '[{{ app_name }}] Đơn #{{ booking_id }} đang giữ chỗ, thanh toán trước {{ expires_at }}', '<p>Xin chào <b>{{ user_name }}</b>, bạn đã giữ chỗ thành công cho <b>{{ event_title }}</b> ({{ seats_text }} - {{ total_amount | vnd }}).</p>'),
(2, 'PAYMENT_SUCCESS', 'EMAIL', '[{{ app_name }}] Thanh toán thành công đơn #{{ booking_id }}', '<p>Xin chào <b>{{ user_name }}</b>, thanh toán {{ payment_code }} ({{ amount | vnd }}) cho đơn #{{ booking_id }} đã thành công.</p>'),
(3, 'TICKET_ISSUED', 'EMAIL', '[{{ app_name }}] Vé điện tử của bạn cho {{ event_title }}', '<p>Xin chào <b>{{ user_name }}</b>, vé điện tử QR cho <b>{{ event_title }}</b> đã được phát hành.</p>'),
(4, 'EVENT_TIME_CHANGED', 'EMAIL', '[{{ app_name }}] {{ event_title }} đổi lịch diễn', '<p>Xin chào <b>{{ user_name }}</b>, sự kiện <b>{{ event_title }}</b> đã đổi lịch từ {{ old_start }} sang {{ new_start }}.</p>'),
(5, 'EVENT_CANCELLED', 'EMAIL', '[{{ app_name }}] {{ event_title }} đã bị hủy', '<p>Xin chào <b>{{ user_name }}</b>, sự kiện <b>{{ event_title }}</b> đã bị hủy. Lý do: {{ reason }}.</p>'),
(6, 'PAYMENT_REFUNDED', 'EMAIL', '[{{ app_name }}] Hoàn tiền đơn #{{ booking_id }}', '<p>Xin chào <b>{{ user_name }}</b>, đơn #{{ booking_id }} đã được hoàn tiền {{ refund_amount | vnd }}. Lý do: {{ reason }}.</p>'),
(7, 'EVENT_REMINDER_24H', 'EMAIL', '[{{ app_name }}] Nhắc lịch: {{ event_title }} sắp diễn ra sau 24 giờ!', '<p>Xin chào <b>{{ user_name }}</b>, sự kiện <b>{{ event_title }}</b> sẽ diễn ra lúc {{ start_time }} tại {{ venue_name }} (kèm file lịch .ics).</p>');

INSERT INTO `notifications` (`id`, `dedupe_key`, `recipient_user_id`, `recipient_destination`, `channel`, `template_code`, `rendered_subject`, `rendered_content`, `event_reference_id`, `status`, `retry_count`, `sent_at`, `created_at`) VALUES
(1, 'BOOKING_HELD:101', '3', 'customer1@gmail.com', 'EMAIL', 'BOOKING_HELD', '[EventHub] Đơn #101 đang giữ chỗ, thanh toán trước 14:30', '<p>Xin chào <b>Nguyễn Văn An</b>, bạn đã giữ chỗ thành công cho <b>TDTU Music Festival 2027</b> (Ghế A01, Vé Đứng Fanzone x1 - 650.000 đ).</p>', '101', 'SENT', 0, DATE_SUB(NOW(), INTERVAL 2 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),
(2, 'TICKET_ISSUED:101', '3', 'customer1@gmail.com', 'EMAIL', 'TICKET_ISSUED', '[EventHub] Vé điện tử của bạn cho TDTU Music Festival 2027', '<p>Xin chào <b>Nguyễn Văn An</b>, vé điện tử QR (<b>TK-2027-AN-VIP01</b>, <b>TK-2027-AN-FAN01</b>) cho <b>TDTU Music Festival 2027</b> đã sẵn sàng.</p>', '101', 'SENT', 0, DATE_SUB(NOW(), INTERVAL 2 DAY), DATE_SUB(NOW(), INTERVAL 2 DAY)),
(3, 'TICKET_ISSUED:103', '4', 'customer2@gmail.com', 'EMAIL', 'TICKET_ISSUED', '[EventHub] Vé điện tử của bạn cho TDTU Music Festival 2027', '<p>Xin chào <b>Trần Thị Bích</b>, vé điện tử QR (<b>TK-2027-BICH-VIP02</b> - Ghế B01) cho <b>TDTU Music Festival 2027</b> đã sẵn sàng.</p>', '103', 'SENT', 0, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
(4, 'PAYMENT_REFUNDED:104', '3', 'customer1@gmail.com', 'EMAIL', 'PAYMENT_REFUNDED', '[EventHub] Hoàn tiền đơn #104', '<p>Xin chào <b>Nguyễn Văn An</b>, đơn #104 đã được hoàn tiền <b>300.000 đ</b>. Lý do: Khách hàng yêu cầu hủy vé ghế C02 theo chính sách sự kiện.</p>', '104', 'SENT', 0, DATE_SUB(NOW(), INTERVAL 3 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY)),
(5, 'TICKET_ISSUED:105', '5', 'customer3@tdtu.edu.vn', 'EMAIL', 'TICKET_ISSUED', '[EventHub] Vé điện tử của bạn cho AI & Cloud Microservices Summit 2027', '<p>Xin chào <b>Lê Hoàng Nam</b>, vé điện tử QR (<b>TK-2027-NAM-STU01</b> - Ghế A01) cho <b>AI & Cloud Microservices Summit 2027</b> đã sẵn sàng.</p>', '105', 'SENT', 0, DATE_SUB(NOW(), INTERVAL 12 HOUR), DATE_SUB(NOW(), INTERVAL 12 HOUR));


-- ==============================================================================
-- 7. REPORTING SERVICE DATABASE
-- ==============================================================================
CREATE DATABASE IF NOT EXISTS `reporting_db` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `reporting_db`;

DROP TABLE IF EXISTS `settlement_reports`;
DROP TABLE IF EXISTS `daily_sales_stats`;
DROP TABLE IF EXISTS `event_sales_summaries`;

CREATE TABLE `event_sales_summaries` (
    `event_id` VARCHAR(50) NOT NULL,
    `organizer_id` VARCHAR(50) NOT NULL DEFAULT '0',
    `total_seats_capacity` INT NOT NULL DEFAULT 0,
    `total_tickets_reserved` INT NOT NULL DEFAULT 0,
    `total_tickets_sold` INT NOT NULL DEFAULT 0,
    `total_tickets_checked_in` INT NOT NULL DEFAULT 0,
    `gross_revenue` DECIMAL(15, 2) NOT NULL DEFAULT 0.00,
    `total_refunded_amount` DECIMAL(15, 2) NOT NULL DEFAULT 0.00,
    `net_revenue` DECIMAL(15, 2) NOT NULL DEFAULT 0.00,
    `last_event_time` DATETIME DEFAULT NULL,
    `last_updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`event_id`),
    KEY `idx_summary_organizer` (`organizer_id`)
) ENGINE=InnoDB;

CREATE TABLE `daily_sales_stats` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `event_id` VARCHAR(50) NOT NULL,
    `stat_date` DATE NOT NULL,
    `tickets_sold_count` INT NOT NULL DEFAULT 0,
    `daily_revenue` DECIMAL(14, 2) NOT NULL DEFAULT 0.00,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_event_daily_stat` (`event_id`, `stat_date`),
    KEY `idx_daily_event` (`event_id`)
) ENGINE=InnoDB;

CREATE TABLE `settlement_reports` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `settlement_code` VARCHAR(50) NOT NULL,
    `event_id` VARCHAR(50) NOT NULL,
    `organizer_id` VARCHAR(50) NOT NULL DEFAULT '0',
    `gross_sales` DECIMAL(15, 2) NOT NULL,
    `platform_fee_percent` DECIMAL(5, 2) NOT NULL DEFAULT 5.00,
    `platform_fee_amount` DECIMAL(15, 2) NOT NULL,
    `payout_amount` DECIMAL(15, 2) NOT NULL,
    `status` VARCHAR(20) NOT NULL DEFAULT 'PENDING' COMMENT 'PENDING, APPROVED, TRANSFERRED, REJECTED',
    `settled_at` DATETIME DEFAULT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_settle_code` (`settlement_code`),
    UNIQUE KEY `uk_settle_event` (`event_id`),
    KEY `idx_settle_organizer` (`organizer_id`)
) ENGINE=InnoDB;

-- Dữ liệu mẫu (Seed Data) cho Reporting Service (Tổng hợp doanh thu, thống kê theo ngày & đối soát 5%)
INSERT INTO `event_sales_summaries` (`event_id`, `organizer_id`, `total_seats_capacity`, `total_tickets_reserved`, `total_tickets_sold`, `total_tickets_checked_in`, `gross_revenue`, `total_refunded_amount`, `net_revenue`, `last_event_time`) VALUES
('1', '6', 530, 1, 15, 4, 3550000.00, 300000.00, 3250000.00, NOW()),
('2', '6', 30, 0, 5, 2, 550000.00, 0.00, 550000.00, NOW()),
('4', '6', 200, 0, 150, 142, 30000000.00, 0.00, 30000000.00, DATE_SUB(NOW(), INTERVAL 10 DAY));

INSERT INTO `daily_sales_stats` (`id`, `event_id`, `stat_date`, `tickets_sold_count`, `daily_revenue`) VALUES
(1, '1', DATE_SUB(CURDATE(), INTERVAL 5 DAY), 3, 360000.00),
(2, '1', DATE_SUB(CURDATE(), INTERVAL 4 DAY), 2, 750000.00),
(3, '1', DATE_SUB(CURDATE(), INTERVAL 3 DAY), 4, 800000.00),
(4, '1', DATE_SUB(CURDATE(), INTERVAL 2 DAY), 2, 650000.00),
(5, '1', DATE_SUB(CURDATE(), INTERVAL 1 DAY), 1, 450000.00),
(6, '1', CURDATE(), 3, 540000.00),
(7, '2', DATE_SUB(CURDATE(), INTERVAL 3 DAY), 2, 300000.00),
(8, '2', DATE_SUB(CURDATE(), INTERVAL 1 DAY), 2, 200000.00),
(9, '2', CURDATE(), 1, 50000.00),
(10, '4', DATE_SUB(CURDATE(), INTERVAL 12 DAY), 150, 30000000.00);

INSERT INTO `settlement_reports` (`id`, `settlement_code`, `event_id`, `organizer_id`, `gross_sales`, `platform_fee_percent`, `platform_fee_amount`, `payout_amount`, `status`, `settled_at`, `created_at`) VALUES
(1, 'STL-1-TDTU27', '1', '6', 3250000.00, 5.00, 162500.00, 3087500.00, 'PENDING', NULL, NOW()),
(2, 'STL-2-AISUM27', '2', '6', 550000.00, 5.00, 27500.00, 522500.00, 'APPROVED', DATE_SUB(NOW(), INTERVAL 2 HOUR), DATE_SUB(NOW(), INTERVAL 1 DAY)),
(3, 'STL-4-ACOUSTIC26', '4', '6', 30000000.00, 5.00, 1500000.00, 28500000.00, 'TRANSFERRED', DATE_SUB(NOW(), INTERVAL 8 DAY), DATE_SUB(NOW(), INTERVAL 9 DAY));
