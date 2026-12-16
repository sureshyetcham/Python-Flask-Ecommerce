-- Optional demo catalogue (2 products; images already ship in /media).
-- Usage:  mysql -u <user> -p ecommerce_db < database/seed.sql
-- Create your admin account afterwards:  flask --app main create-admin you@example.com
SET NAMES utf8mb4;

INSERT INTO products (product_name, current_price, previous_price, in_stock, product_picture, flash_sale, date_added) VALUES
('HP', 60000.00, 70000.00, 5, 'Lava_v2.webp', 1, '2026-06-11 16:21:53'),
('Noise Smart Watch', 3000.00, 5000.00, 3, 'smart_watch.jpg', 1, '2026-06-14 09:53:35');
