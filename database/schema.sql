-- ShopEase database schema (MySQL 8 / MariaDB 10.4+)
-- Usage:  mysql -u root -p < database/schema.sql      (optional — the app also creates missing tables on start)

CREATE DATABASE IF NOT EXISTS ecommerce_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE ecommerce_db;

CREATE TABLE customers (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	email VARCHAR(120) NOT NULL, 
	username VARCHAR(80) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	is_admin BOOL NOT NULL DEFAULT false, 
	date_joined DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE products (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	product_name VARCHAR(150) NOT NULL, 
	current_price NUMERIC(10, 2) NOT NULL, 
	previous_price NUMERIC(10, 2) NOT NULL, 
	in_stock INTEGER NOT NULL, 
	product_picture VARCHAR(255) NOT NULL, 
	flash_sale BOOL NOT NULL DEFAULT false, 
	date_added DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE cart_items (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	quantity INTEGER NOT NULL, 
	customer_link INTEGER NOT NULL, 
	product_link INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_cart_customer_product UNIQUE (customer_link, product_link), 
	FOREIGN KEY(customer_link) REFERENCES customers (id) ON DELETE CASCADE, 
	FOREIGN KEY(product_link) REFERENCES products (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE orders (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	quantity INTEGER NOT NULL, 
	price NUMERIC(10, 2) NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	payment_id VARCHAR(100) NOT NULL, 
	created_at DATETIME NOT NULL, 
	customer_link INTEGER NOT NULL, 
	product_link INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(customer_link) REFERENCES customers (id), 
	FOREIGN KEY(product_link) REFERENCES products (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX ix_orders_customer_link ON orders (customer_link);
CREATE INDEX ix_orders_payment_id ON orders (payment_id);
CREATE INDEX ix_orders_product_link ON orders (product_link);
