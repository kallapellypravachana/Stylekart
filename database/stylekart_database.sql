-- ============================================================================
-- StyleKart E-Commerce MySQL Database Schema & Seed Data
-- Compatible with MySQL 8.0 / 8.4 and MySQL Workbench 8.0 CE
-- ============================================================================

CREATE DATABASE IF NOT EXISTS `stylekart_db`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `stylekart_db`;

SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS `reviews`;
DROP TABLE IF EXISTS `order_items`;
DROP TABLE IF EXISTS `orders`;
DROP TABLE IF EXISTS `addresses`;
DROP TABLE IF EXISTS `wishlist_items`;
DROP TABLE IF EXISTS `cart_items`;
DROP TABLE IF EXISTS `inventory`;
DROP TABLE IF EXISTS `product_variants`;
DROP TABLE IF EXISTS `product_images`;
DROP TABLE IF EXISTS `products`;
DROP TABLE IF EXISTS `categories`;
DROP TABLE IF EXISTS `admins`;
DROP TABLE IF EXISTS `users`;

SET FOREIGN_KEY_CHECKS = 1;

-- ----------------------------------------------------------------------------
-- 1. users (Customers)
-- ----------------------------------------------------------------------------
CREATE TABLE `users` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `full_name` VARCHAR(120) NOT NULL,
  `email` VARCHAR(160) NOT NULL,
  `phone` VARCHAR(20) NOT NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_users_email` (`email`),
  KEY `idx_users_phone` (`phone`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 2. admins (Separate Admin Authentication Table)
-- ----------------------------------------------------------------------------
CREATE TABLE `admins` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `full_name` VARCHAR(120) NOT NULL,
  `username` VARCHAR(60) NOT NULL,
  `email` VARCHAR(160) NOT NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `role` VARCHAR(40) NOT NULL DEFAULT 'superadmin',
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `last_login_at` TIMESTAMP NULL DEFAULT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_admins_username` (`username`),
  UNIQUE KEY `uq_admins_email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 3. categories (Sections & Subcategories)
-- ----------------------------------------------------------------------------
CREATE TABLE `categories` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `parent_id` INT UNSIGNED NULL DEFAULT NULL,
  `section` ENUM('women', 'men', 'accessories') NOT NULL,
  `name` VARCHAR(100) NOT NULL,
  `slug` VARCHAR(120) NOT NULL,
  `description` VARCHAR(255) NULL DEFAULT NULL,
  `display_order` INT NOT NULL DEFAULT 0,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_categories_slug` (`slug`),
  KEY `idx_categories_section` (`section`),
  KEY `idx_categories_parent` (`parent_id`),
  CONSTRAINT `fk_categories_parent`
    FOREIGN KEY (`parent_id`) REFERENCES `categories` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 4. products
-- ----------------------------------------------------------------------------
CREATE TABLE `products` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `category_id` INT UNSIGNED NOT NULL,
  `section` ENUM('women', 'men', 'accessories') NOT NULL,
  `name` VARCHAR(180) NOT NULL,
  `slug` VARCHAR(200) NOT NULL,
  `brand` VARCHAR(80) NOT NULL DEFAULT 'StyleKart Studio',
  `description` TEXT NOT NULL,
  `price` DECIMAL(10, 2) NOT NULL,
  `discount_percent` DECIMAL(5, 2) NOT NULL DEFAULT 0.00,
  `is_featured` TINYINT(1) NOT NULL DEFAULT 0,
  `is_new_arrival` TINYINT(1) NOT NULL DEFAULT 0,
  `is_best_seller` TINYINT(1) NOT NULL DEFAULT 0,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_products_slug` (`slug`),
  KEY `idx_products_section` (`section`, `is_active`),
  KEY `idx_products_category` (`category_id`),
  KEY `idx_products_flags` (`is_featured`, `is_new_arrival`, `is_best_seller`),
  CONSTRAINT `fk_products_category`
    FOREIGN KEY (`category_id`) REFERENCES `categories` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 5. product_images
-- ----------------------------------------------------------------------------
CREATE TABLE `product_images` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `product_id` INT UNSIGNED NOT NULL,
  `image_url` VARCHAR(255) NOT NULL,
  `alt_text` VARCHAR(200) NULL DEFAULT NULL,
  `is_primary` TINYINT(1) NOT NULL DEFAULT 0,
  `display_order` INT NOT NULL DEFAULT 0,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_product_images_product` (`product_id`, `is_primary`),
  CONSTRAINT `fk_product_images_product`
    FOREIGN KEY (`product_id`) REFERENCES `products` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 6. product_variants (Size + Colour combinations)
-- ----------------------------------------------------------------------------
CREATE TABLE `product_variants` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `product_id` INT UNSIGNED NOT NULL,
  `size` VARCHAR(30) NOT NULL DEFAULT 'One Size',
  `color` VARCHAR(50) NOT NULL DEFAULT 'Classic',
  `color_hex` VARCHAR(16) NOT NULL DEFAULT '#D63384',
  `sku` VARCHAR(80) NOT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_variants_sku` (`sku`),
  UNIQUE KEY `uq_variants_product_size_color` (`product_id`, `size`, `color`),
  KEY `idx_variants_size` (`size`),
  KEY `idx_variants_color` (`color`),
  CONSTRAINT `fk_variants_product`
    FOREIGN KEY (`product_id`) REFERENCES `products` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 7. inventory (Stock per variant)
-- ----------------------------------------------------------------------------
CREATE TABLE `inventory` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `product_id` INT UNSIGNED NOT NULL,
  `variant_id` INT UNSIGNED NOT NULL,
  `stock_quantity` INT NOT NULL DEFAULT 0,
  `low_stock_threshold` INT NOT NULL DEFAULT 5,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_inventory_variant` (`variant_id`),
  KEY `idx_inventory_product` (`product_id`),
  CONSTRAINT `fk_inventory_product`
    FOREIGN KEY (`product_id`) REFERENCES `products` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_inventory_variant`
    FOREIGN KEY (`variant_id`) REFERENCES `product_variants` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 8. cart_items
-- ----------------------------------------------------------------------------
CREATE TABLE `cart_items` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` INT UNSIGNED NOT NULL,
  `product_id` INT UNSIGNED NOT NULL,
  `variant_id` INT UNSIGNED NOT NULL,
  `quantity` INT NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_cart_user_variant` (`user_id`, `variant_id`),
  KEY `idx_cart_user` (`user_id`),
  CONSTRAINT `fk_cart_user`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_cart_product`
    FOREIGN KEY (`product_id`) REFERENCES `products` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_cart_variant`
    FOREIGN KEY (`variant_id`) REFERENCES `product_variants` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 9. wishlist_items
-- ----------------------------------------------------------------------------
CREATE TABLE `wishlist_items` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` INT UNSIGNED NOT NULL,
  `product_id` INT UNSIGNED NOT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_wishlist_user_product` (`user_id`, `product_id`),
  KEY `idx_wishlist_user` (`user_id`),
  CONSTRAINT `fk_wishlist_user`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_wishlist_product`
    FOREIGN KEY (`product_id`) REFERENCES `products` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 10. addresses
-- ----------------------------------------------------------------------------
CREATE TABLE `addresses` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` INT UNSIGNED NOT NULL,
  `full_name` VARCHAR(120) NOT NULL,
  `phone` VARCHAR(20) NOT NULL,
  `address_line` VARCHAR(300) NOT NULL,
  `city` VARCHAR(100) NOT NULL,
  `state` VARCHAR(100) NOT NULL,
  `pin_code` VARCHAR(12) NOT NULL,
  `is_default` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_addresses_user` (`user_id`),
  CONSTRAINT `fk_addresses_user`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 11. orders (Cash on Delivery Only)
-- ----------------------------------------------------------------------------
CREATE TABLE `orders` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `order_number` VARCHAR(40) NOT NULL,
  `user_id` INT UNSIGNED NOT NULL,
  `address_id` INT UNSIGNED NULL DEFAULT NULL,
  `customer_name` VARCHAR(120) NOT NULL,
  `customer_phone` VARCHAR(20) NOT NULL,
  `delivery_address` VARCHAR(300) NOT NULL,
  `city` VARCHAR(100) NOT NULL,
  `state` VARCHAR(100) NOT NULL,
  `pin_code` VARCHAR(12) NOT NULL,
  `payment_method` ENUM('Cash on Delivery') NOT NULL DEFAULT 'Cash on Delivery',
  `subtotal_amount` DECIMAL(10, 2) NOT NULL,
  `shipping_amount` DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  `total_amount` DECIMAL(10, 2) NOT NULL,
  `status` ENUM('Pending', 'Confirmed', 'Packed', 'Shipped', 'Delivered', 'Cancelled') NOT NULL DEFAULT 'Pending',
  `notes` VARCHAR(500) NULL DEFAULT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_orders_number` (`order_number`),
  KEY `idx_orders_user` (`user_id`, `created_at`),
  KEY `idx_orders_status` (`status`),
  CONSTRAINT `fk_orders_user`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_orders_address`
    FOREIGN KEY (`address_id`) REFERENCES `addresses` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 12. order_items
-- ----------------------------------------------------------------------------
CREATE TABLE `order_items` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `order_id` INT UNSIGNED NOT NULL,
  `product_id` INT UNSIGNED NOT NULL,
  `variant_id` INT UNSIGNED NULL DEFAULT NULL,
  `product_name` VARCHAR(180) NOT NULL,
  `size` VARCHAR(30) NOT NULL,
  `color` VARCHAR(50) NOT NULL,
  `unit_price` DECIMAL(10, 2) NOT NULL,
  `discount_percent` DECIMAL(5, 2) NOT NULL DEFAULT 0.00,
  `final_unit_price` DECIMAL(10, 2) NOT NULL,
  `quantity` INT NOT NULL,
  `line_total` DECIMAL(10, 2) NOT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_order_items_order` (`order_id`),
  KEY `idx_order_items_product` (`product_id`),
  CONSTRAINT `fk_order_items_order`
    FOREIGN KEY (`order_id`) REFERENCES `orders` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_order_items_product`
    FOREIGN KEY (`product_id`) REFERENCES `products` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT `fk_order_items_variant`
    FOREIGN KEY (`variant_id`) REFERENCES `product_variants` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 13. reviews (Verified Buyers Only)
-- ----------------------------------------------------------------------------
CREATE TABLE `reviews` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `product_id` INT UNSIGNED NOT NULL,
  `user_id` INT UNSIGNED NOT NULL,
  `order_id` INT UNSIGNED NULL DEFAULT NULL,
  `rating` TINYINT NOT NULL,
  `title` VARCHAR(150) NOT NULL,
  `comment` TEXT NOT NULL,
  `is_verified_purchase` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_reviews_product_user` (`product_id`, `user_id`),
  KEY `idx_reviews_product` (`product_id`),
  CONSTRAINT `chk_reviews_rating` CHECK (`rating` BETWEEN 1 AND 5),
  CONSTRAINT `fk_reviews_product`
    FOREIGN KEY (`product_id`) REFERENCES `products` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_reviews_user`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_reviews_order`
    FOREIGN KEY (`order_id`) REFERENCES `orders` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================================
-- SEED DATA: Categories, 24 Fashion Products, Images, Variants & Inventory
-- ============================================================================

-- Top-level sections (IDs 1-3)
INSERT INTO `categories` (`id`, `parent_id`, `section`, `name`, `slug`, `description`, `display_order`) VALUES
(1, NULL, 'women', 'Women', 'women', 'Contemporary dresses, tops, kurtis, denim, and festive ethnic wear.', 1),
(2, NULL, 'men', 'Men', 'men', 'Tailored shirts, Supima tees, selvedge denim, chinos, and formal wear.', 2),
(3, NULL, 'accessories', 'Accessories', 'accessories', 'Watches, handbags, fine jewellery, sunglasses, belts, and wallets.', 3);

-- Subcategories (IDs 4-20)
INSERT INTO `categories` (`id`, `parent_id`, `section`, `name`, `slug`, `description`, `display_order`) VALUES
(4, 1, 'women', 'Tops', 'women-tops', 'Chic satin, knit, and everyday tops for women.', 1),
(5, 1, 'women', 'Dresses', 'women-dresses', 'Flowing chiffon, wrap, and occasion dresses.', 2),
(6, 1, 'women', 'Kurtis & Kurta Sets', 'women-kurtis', 'Handcrafted chikankari and embroidered kurta sets.', 3),
(7, 1, 'women', 'Jeans & Trousers', 'women-jeans-trousers', 'High-waist denim jeans and tailored linen trousers.', 4),
(8, 1, 'women', 'Ethnic Wear', 'women-ethnic', 'Festive anarkalis, sarees, and contemporary ethnic ensembles.', 5),
(9, 2, 'men', 'Shirts', 'men-shirts', 'Crisp Oxford and tailored shirts for work and weekends.', 1),
(10, 2, 'men', 'T-Shirts', 'men-tshirts', 'Supima cotton crew necks and textured knit polos.', 2),
(11, 2, 'men', 'Jeans', 'men-jeans', 'Selvedge and stretch tapered denim.', 3),
(12, 2, 'men', 'Trousers', 'men-trousers', 'Pleated tailored wool-blend and smart trousers.', 4),
(13, 2, 'men', 'Casual Wear', 'men-casual', 'Breathable linen resort shirts and stretch chinos.', 5),
(14, 2, 'men', 'Formal Wear', 'men-formal', 'Sharp blazers and evening tailoring.', 6),
(15, 3, 'accessories', 'Watches', 'accessories-watches', 'Minimalist chronographs and metallic mesh watches.', 1),
(16, 3, 'accessories', 'Handbags', 'accessories-handbags', 'Quilted shoulder bags and structured mini totes.', 2),
(17, 3, 'accessories', 'Jewellery', 'accessories-jewellery', 'Statement pearl earrings and layered gold pendants.', 3),
(18, 3, 'accessories', 'Sunglasses', 'accessories-sunglasses', 'UV400 cat-eye and polarized fashion eyewear.', 4),
(19, 3, 'accessories', 'Belts', 'accessories-belts', 'Full-grain reversible leather belts.', 5),
(20, 3, 'accessories', 'Wallets', 'accessories-wallets', 'Slim RFID-protected leather bifold wallets.', 6);

-- 24 Products (8 Women, 8 Men, 8 Accessories)
INSERT INTO `products` (`id`, `category_id`, `section`, `name`, `slug`, `brand`, `description`, `price`, `discount_percent`, `is_featured`, `is_new_arrival`, `is_best_seller`, `is_active`) VALUES
-- Women (1-8)
(1, 4, 'women', 'Blush Satin Peplum Top', 'blush-satin-peplum-top', 'StyleKart Atelier', 'Luminous fluid-satin peplum blouse featuring soft flutter sleeves, a sweetheart neckline, and a cinched waist for effortless desk-to-dinner styling.', 1499.00, 15.00, 1, 1, 0, 1),
(2, 5, 'women', 'Rose Chiffon Midi Wrap Dress', 'rose-chiffon-midi-wrap-dress', 'Roselle Studio', 'Airy pleated chiffon wrap dress with an adjustable waist tie, blouson cuffs, and graceful midi drape crafted for brunches and evening soirees.', 2699.00, 20.00, 1, 0, 1, 1),
(3, 6, 'women', 'Pastel Pink Chikankari Kurti Set', 'pastel-pink-chikankari-kurti-set', 'Noor Heritage', 'Hand-embroidered Lucknowi chikankari cotton-mul kurti paired with matching scalloped palazzos and a featherlight organza dupatta.', 2299.00, 10.00, 1, 1, 1, 1),
(4, 7, 'women', 'High-Waist Wide-Leg Denim Jeans', 'high-waist-wide-leg-denim-jeans', 'StyleKart Denim', 'Structured yet breathable 11oz cotton denim cut in a flattering high-rise wide-leg silhouette with contrast stitching.', 1999.00, 0.00, 0, 1, 1, 1),
(5, 7, 'women', 'Lavender Linen Tailored Trousers', 'lavender-linen-tailored-trousers', 'Roselle Studio', 'European flax-linen trousers in soft lavender with front pleats, side pockets, and a clean tapered hem.', 1849.00, 10.00, 0, 1, 0, 1),
(6, 8, 'women', 'Floral Organza Festive Anarkali Gown', 'floral-organza-festive-anarkali', 'Noor Heritage', 'Floor-sweeping mauve organza anarkali embellished with delicate gota patti borders and silk lining for celebrations.', 3899.00, 25.00, 1, 0, 1, 1),
(7, 8, 'women', 'Zari Embroidered Silk Blend Saree', 'zari-embroidered-silk-saree', 'Noor Heritage', 'Rich magenta-rose silk blend saree woven with fine antique gold zari borders, complete with an unstitched brocade blouse piece.', 4499.00, 15.00, 1, 0, 0, 1),
(8, 4, 'women', 'Ribbed Cropped Knit Cardigan Top', 'ribbed-cropped-knit-cardigan', 'StyleKart Studio', 'Soft viscose-blend ribbed knit cardigan with pearlized buttons that layers effortlessly over high-rise denim or slip dresses.', 1299.00, 10.00, 0, 1, 0, 1),

-- Men (9-16)
(9, 9, 'men', 'Tailored Oxford Cotton Slim Shirt', 'tailored-oxford-cotton-slim-shirt', 'Verve & Loom', 'Breathable combed Oxford cotton button-down shirt with a structured collar and clean curved hem for smart-casual versatility.', 1799.00, 15.00, 1, 0, 1, 1),
(10, 10, 'men', 'Heavyweight Supima Crew T-Shirt', 'heavyweight-supima-crew-tshirt', 'StyleKart Essential', '240 GSM ultra-soft Supima cotton jersey tee engineered for shape retention, zero-shrinkage comfort, and everyday layering.', 899.00, 10.00, 0, 1, 1, 1),
(11, 11, 'men', 'Selvedge Tapered Indigo Jeans', 'selvedge-tapered-indigo-jeans', 'StyleKart Denim', 'Classic mid-rise tapered jeans in deep raw-wash indigo denim with subtle stretch for all-day movement.', 2499.00, 20.00, 1, 0, 1, 1),
(12, 12, 'men', 'Pleated Tailored Formal Trousers', 'pleated-tailored-formal-trousers', 'Verve & Loom', 'Crease-resistant wool-blend formal trousers featuring single front pleats, concealed hook closure, and crisp drape.', 2199.00, 10.00, 0, 0, 1, 1),
(13, 14, 'men', 'Tailored Charcoal Formal Blazer', 'tailored-charcoal-formal-blazer', 'Verve & Loom', 'Single-breasted two-button blazer in textured charcoal suiting with satin half-lining and notched lapels.', 4999.00, 20.00, 1, 1, 0, 1),
(14, 13, 'men', 'Relaxed Linen Resort Casual Shirt', 'relaxed-linen-resort-shirt', 'StyleKart Studio', 'Lightweight pure linen resort-collar shirt in sage olive, pre-washed for effortless coastal comfort.', 1649.00, 15.00, 0, 1, 0, 1),
(15, 10, 'men', 'Textured Knit Zip Polo T-Shirt', 'textured-knit-zip-polo', 'StyleKart Studio', 'Fine-gauge pique knit polo featuring a polished quarter-zip placket and ribbed cuffs in deep plum wine.', 1399.00, 0.00, 1, 1, 0, 1),
(16, 13, 'men', 'Stretch Olive Chino Trousers', 'stretch-olive-chino-trousers', 'StyleKart Essential', 'Garment-dyed twill chinos with 2% elastane stretch, reinforced pockets, and a modern slim-straight leg.', 1899.00, 10.00, 0, 0, 1, 1),

-- Accessories (17-24)
(17, 15, 'accessories', 'Rose Gold Mesh Chronograph Watch', 'rose-gold-mesh-chronograph-watch', 'Aurelia Time', 'Minimalist sunray-dial watch encased in brushed rose-gold stainless steel with a Milanese mesh strap and water resistance up to 3 ATM.', 3499.00, 20.00, 1, 1, 1, 1),
(18, 16, 'accessories', 'Quilted Blush Vegan Leather Handbag', 'quilted-blush-leather-handbag', 'Roselle Studio', 'Diamond-quilted shoulder handbag finished with matte rose-gold chain hardware, zip pocket, and magnetic flap closure.', 2799.00, 15.00, 1, 1, 1, 1),
(19, 17, 'accessories', 'Pearl & Amethyst Drop Earrings', 'pearl-amethyst-drop-earrings', 'Aurelia Fine', 'Hypoallergenic gold-plated drop earrings pairing luminous freshwater pearls with faceted lavender amethyst stones.', 999.00, 10.00, 0, 1, 0, 1),
(20, 18, 'accessories', 'UV400 Cat-Eye Fashion Sunglasses', 'uv400-cateye-sunglasses', 'Roselle Studio', 'Sculpted acetate cat-eye sunglasses offering 100% UVA/UVB protection with gradient rose-tinted polarized lenses.', 1299.00, 15.00, 1, 0, 1, 1),
(21, 19, 'accessories', 'Reversible Full-Grain Leather Belt', 'reversible-fullgrain-leather-belt', 'Verve & Loom', 'Two-in-one black and warm tan full-grain leather belt with a rotating brushed-gunmetal buckle.', 1199.00, 0.00, 0, 0, 1, 1),
(22, 20, 'accessories', 'Minimalist RFID Leather Bifold Wallet', 'minimalist-rfid-bifold-wallet', 'Verve & Loom', 'Slim vegetable-tanned leather bifold wallet with RFID-shielded lining, six card slots, and twin currency sleeves.', 1099.00, 10.00, 0, 1, 0, 1),
(23, 17, 'accessories', 'Layered Vermeil Pendant Necklace', 'layered-vermeil-pendant-necklace', 'Aurelia Fine', 'Delicate dual-strand 18k gold-vermeil necklace featuring a sculpted coin medallion and adjustable lobster clasp.', 1499.00, 20.00, 1, 1, 0, 1),
(24, 16, 'accessories', 'Structured Mauve Crossbody Mini Tote', 'structured-mauve-mini-tote', 'Roselle Studio', 'Compact architectural mini tote crafted in pebble-grain faux leather with detachable crossbody strap and top handles.', 2299.00, 10.00, 0, 1, 1, 1);

-- Product Images (primary + detail view using distinct local static images)
INSERT INTO `product_images` (`product_id`, `image_url`, `alt_text`, `is_primary`, `display_order`) VALUES
(1, '/static/images/women/blush-satin-peplum-top.png', 'Blush Satin Peplum Top front view', 1, 1),
(1, '/static/images/women/ribbed-cropped-cardigan-top.png', 'Blush Satin Peplum Top styling inspiration', 0, 2),
(2, '/static/images/women/rose-chiffon-wrap-dress.png', 'Rose Chiffon Midi Wrap Dress', 1, 1),
(2, '/static/images/women/floral-organza-ethnic-anarkali.png', 'Rose Chiffon Midi Wrap Dress drape detail', 0, 2),
(3, '/static/images/women/pastel-pink-chikankari-kurti-set.png', 'Pastel Pink Chikankari Kurti Set', 1, 1),
(4, '/static/images/women/high-waist-wide-leg-jeans.png', 'High-Waist Wide-Leg Denim Jeans', 1, 1),
(5, '/static/images/women/lavender-linen-tailored-trousers.png', 'Lavender Linen Tailored Trousers', 1, 1),
(6, '/static/images/women/floral-organza-ethnic-anarkali.png', 'Floral Organza Festive Anarkali Gown', 1, 1),
(7, '/static/images/women/embroidered-silk-saree.png', 'Zari Embroidered Silk Blend Saree', 1, 1),
(8, '/static/images/women/ribbed-cropped-cardigan-top.png', 'Ribbed Cropped Knit Cardigan Top', 1, 1),
(9, '/static/images/men/oxford-cotton-slim-shirt.png', 'Tailored Oxford Cotton Slim Shirt', 1, 1),
(10, '/static/images/men/supima-crew-neck-tshirt.png', 'Heavyweight Supima Crew T-Shirt', 1, 1),
(11, '/static/images/men/selvedge-tapered-indigo-jeans.png', 'Selvedge Tapered Indigo Jeans', 1, 1),
(12, '/static/images/men/pleated-wool-formal-trousers.png', 'Pleated Tailored Formal Trousers', 1, 1),
(13, '/static/images/men/charcoal-two-piece-blazer.png', 'Tailored Charcoal Formal Blazer', 1, 1),
(14, '/static/images/men/linen-resort-casual-shirt.png', 'Relaxed Linen Resort Casual Shirt', 1, 1),
(15, '/static/images/men/knitted-zip-polo-tshirt.png', 'Textured Knit Zip Polo T-Shirt', 1, 1),
(16, '/static/images/men/olive-chino-utility-trousers.png', 'Stretch Olive Chino Trousers', 1, 1),
(17, '/static/images/accessories/rose-gold-mesh-watch.png', 'Rose Gold Mesh Chronograph Watch', 1, 1),
(18, '/static/images/accessories/quilted-blush-leather-handbag.png', 'Quilted Blush Vegan Leather Handbag', 1, 1),
(19, '/static/images/accessories/pearl-amethyst-drop-earrings.png', 'Pearl & Amethyst Drop Earrings', 1, 1),
(20, '/static/images/accessories/tortoiseshell-cateye-sunglasses.png', 'UV400 Cat-Eye Fashion Sunglasses', 1, 1),
(21, '/static/images/accessories/reversible-fullgrain-belt.png', 'Reversible Full-Grain Leather Belt', 1, 1),
(22, '/static/images/accessories/minimalist-rfid-bifold-wallet.png', 'Minimalist RFID Leather Bifold Wallet', 1, 1),
(23, '/static/images/accessories/layered-gold-pendant-necklace.png', 'Layered Vermeil Pendant Necklace', 1, 1),
(24, '/static/images/accessories/structured-mauve-mini-tote.png', 'Structured Mauve Crossbody Mini Tote', 1, 1);

-- Product Variants (Sizes & Colours)
INSERT INTO `product_variants` (`id`, `product_id`, `size`, `color`, `color_hex`, `sku`) VALUES
-- P1: Blush Satin Peplum Top
(1, 1, 'S', 'Blush Pink', '#F4A8B8', 'SK-W1-S-BP'),
(2, 1, 'M', 'Blush Pink', '#F4A8B8', 'SK-W1-M-BP'),
(3, 1, 'L', 'Blush Pink', '#F4A8B8', 'SK-W1-L-BP'),
(4, 1, 'M', 'Ivory', '#FAF5F0', 'SK-W1-M-IV'),
-- P2: Rose Chiffon Midi Wrap Dress
(5, 2, 'S', 'Rose Pink', '#E87A90', 'SK-W2-S-RP'),
(6, 2, 'M', 'Rose Pink', '#E87A90', 'SK-W2-M-RP'),
(7, 2, 'L', 'Rose Pink', '#E87A90', 'SK-W2-L-RP'),
(8, 2, 'M', 'Plum', '#7C4D79', 'SK-W2-M-PL'),
-- P3: Pastel Pink Chikankari Kurti Set
(9, 3, 'S', 'Pastel Pink', '#F6C1CC', 'SK-W3-S-PP'),
(10, 3, 'M', 'Pastel Pink', '#F6C1CC', 'SK-W3-M-PP'),
(11, 3, 'L', 'Pastel Pink', '#F6C1CC', 'SK-W3-L-PP'),
(12, 3, 'XL', 'Pastel Pink', '#F6C1CC', 'SK-W3-XL-PP'),
-- P4: High-Waist Wide-Leg Denim Jeans
(13, 4, '28', 'Classic Indigo', '#3A506B', 'SK-W4-28-IN'),
(14, 4, '30', 'Classic Indigo', '#3A506B', 'SK-W4-30-IN'),
(15, 4, '32', 'Classic Indigo', '#3A506B', 'SK-W4-32-IN'),
(16, 4, '30', 'Ice Blue', '#9EB7CE', 'SK-W4-30-IB'),
-- P5: Lavender Linen Tailored Trousers
(17, 5, 'S', 'Soft Lavender', '#C8B6E2', 'SK-W5-S-LV'),
(18, 5, 'M', 'Soft Lavender', '#C8B6E2', 'SK-W5-M-LV'),
(19, 5, 'L', 'Soft Lavender', '#C8B6E2', 'SK-W5-L-LV'),
(20, 5, 'M', 'Sand', '#DFD3C3', 'SK-W5-M-SD'),
-- P6: Floral Organza Festive Anarkali Gown
(21, 6, 'S', 'Mauve Pink', '#D98695', 'SK-W6-S-MV'),
(22, 6, 'M', 'Mauve Pink', '#D98695', 'SK-W6-M-MV'),
(23, 6, 'L', 'Mauve Pink', '#D98695', 'SK-W6-L-MV'),
(24, 6, 'XL', 'Champagne', '#EED9C4', 'SK-W6-XL-CH'),
-- P7: Zari Embroidered Silk Blend Saree
(25, 7, 'Free Size', 'Magenta Rose', '#C24675', 'SK-W7-FS-MR'),
(26, 7, 'Free Size', 'Blush Gold', '#E3B4C2', 'SK-W7-FS-BG'),
-- P8: Ribbed Cropped Knit Cardigan Top
(27, 8, 'XS', 'Lilac', '#B89AD9', 'SK-W8-XS-LL'),
(28, 8, 'S', 'Lilac', '#B89AD9', 'SK-W8-S-LL'),
(29, 8, 'M', 'Lilac', '#B89AD9', 'SK-W8-M-LL'),
(30, 8, 'M', 'Cream', '#F7F1EB', 'SK-W8-M-CR'),

-- P9: Tailored Oxford Cotton Slim Shirt
(31, 9, 'M', 'Sky Blue', '#8AB4D8', 'SK-M9-M-SB'),
(32, 9, 'L', 'Sky Blue', '#8AB4D8', 'SK-M9-L-SB'),
(33, 9, 'XL', 'Sky Blue', '#8AB4D8', 'SK-M9-XL-SB'),
(34, 9, 'L', 'Crisp White', '#F8F9FA', 'SK-M9-L-CW'),
-- P10: Heavyweight Supima Crew T-Shirt
(35, 10, 'S', 'Charcoal', '#2E2E38', 'SK-M10-S-CH'),
(36, 10, 'M', 'Charcoal', '#2E2E38', 'SK-M10-M-CH'),
(37, 10, 'L', 'Charcoal', '#2E2E38', 'SK-M10-L-CH'),
(38, 10, 'M', 'Dusty Rose', '#C98A95', 'SK-M10-M-DR'),
-- P11: Selvedge Tapered Indigo Jeans
(39, 11, '30', 'Deep Indigo', '#273B5B', 'SK-M11-30-DI'),
(40, 11, '32', 'Deep Indigo', '#273B5B', 'SK-M11-32-DI'),
(41, 11, '34', 'Deep Indigo', '#273B5B', 'SK-M11-34-DI'),
(42, 11, '32', 'Washed Slate', '#5C6B73', 'SK-M11-32-WS'),
-- P12: Pleated Tailored Formal Trousers
(43, 12, '30', 'Slate Charcoal', '#3D405B', 'SK-M12-30-SC'),
(44, 12, '32', 'Slate Charcoal', '#3D405B', 'SK-M12-32-SC'),
(45, 12, '34', 'Slate Charcoal', '#3D405B', 'SK-M12-34-SC'),
(46, 12, '32', 'Ash Grey', '#9A9B9F', 'SK-M12-32-AG'),
-- P13: Tailored Charcoal Formal Blazer
(47, 13, 'M', 'Midnight Charcoal', '#262936', 'SK-M13-M-MC'),
(48, 13, 'L', 'Midnight Charcoal', '#262936', 'SK-M13-L-MC'),
(49, 13, 'XL', 'Midnight Charcoal', '#262936', 'SK-M13-XL-MC'),
(50, 13, 'L', 'Navy', '#1D3557', 'SK-M13-L-NV'),
-- P14: Relaxed Linen Resort Casual Shirt
(51, 14, 'S', 'Sage Olive', '#7C8B74', 'SK-M14-S-SO'),
(52, 14, 'M', 'Sage Olive', '#7C8B74', 'SK-M14-M-SO'),
(53, 14, 'L', 'Sage Olive', '#7C8B74', 'SK-M14-L-SO'),
(54, 14, 'M', 'Ivory', '#F5EFE6', 'SK-M14-M-IV'),
-- P15: Textured Knit Zip Polo T-Shirt
(55, 15, 'S', 'Plum Wine', '#6A3E5B', 'SK-M15-S-PW'),
(56, 15, 'M', 'Plum Wine', '#6A3E5B', 'SK-M15-M-PW'),
(57, 15, 'L', 'Plum Wine', '#6A3E5B', 'SK-M15-L-PW'),
(58, 15, 'M', 'Black', '#1C1C21', 'SK-M15-M-BK'),
-- P16: Stretch Olive Chino Trousers
(59, 16, '30', 'Olive', '#556B2F', 'SK-M16-30-OL'),
(60, 16, '32', 'Olive', '#556B2F', 'SK-M16-32-OL'),
(61, 16, '34', 'Olive', '#556B2F', 'SK-M16-34-OL'),
(62, 16, '32', 'Khaki', '#C3B091', 'SK-M16-32-KH'),

-- P17-P24: Accessories
(63, 17, 'One Size', 'Rose Gold', '#E0A899', 'SK-A17-OS-RG'),
(64, 17, 'One Size', 'Silver', '#C0C0C0', 'SK-A17-OS-SV'),
(65, 18, 'One Size', 'Blush Pink', '#F2B5C4', 'SK-A18-OS-BP'),
(66, 18, 'One Size', 'Mauve', '#9E7B9B', 'SK-A18-OS-MV'),
(67, 19, 'One Size', 'Pearl Rose', '#F3DCE3', 'SK-A19-OS-PR'),
(68, 19, 'One Size', 'Gold', '#D4AF37', 'SK-A19-OS-GD'),
(69, 20, 'One Size', 'Tortoiseshell', '#6E473B', 'SK-A20-OS-TS'),
(70, 20, 'One Size', 'Blush Frame', '#E8A4B8', 'SK-A20-OS-BF'),
(71, 21, 'M', 'Black/Tan', '#2F2929', 'SK-A21-M-BT'),
(72, 21, 'L', 'Black/Tan', '#2F2929', 'SK-A21-L-BT'),
(73, 21, 'XL', 'Espresso', '#4A3228', 'SK-A21-XL-ES'),
(74, 22, 'One Size', 'Espresso', '#4A3228', 'SK-A22-OS-ES'),
(75, 22, 'One Size', 'Plum', '#5D3A56', 'SK-A22-OS-PL'),
(76, 23, 'One Size', 'Warm Gold', '#D9B36C', 'SK-A23-OS-WG'),
(77, 23, 'One Size', 'Rose Gold', '#E0A899', 'SK-A23-OS-RG'),
(78, 24, 'One Size', 'Mauve', '#B388A4', 'SK-A24-OS-MV'),
(79, 24, 'One Size', 'Cream', '#F5EDE6', 'SK-A24-OS-CR');

-- Inventory rows for every variant
INSERT INTO `inventory` (`product_id`, `variant_id`, `stock_quantity`, `low_stock_threshold`) VALUES
(1, 1, 14, 5), (1, 2, 22, 5), (1, 3, 18, 5), (1, 4, 12, 5),
(2, 5, 10, 5), (2, 6, 16, 5), (2, 7, 11, 5), (2, 8, 9, 5),
(3, 9, 15, 5), (3, 10, 20, 5), (3, 11, 14, 5), (3, 12, 8, 5),
(4, 13, 12, 5), (4, 14, 18, 5), (4, 15, 15, 5), (4, 16, 10, 5),
(5, 17, 11, 5), (5, 18, 17, 5), (5, 19, 12, 5), (5, 20, 9, 5),
(6, 21, 7, 4), (6, 22, 12, 4), (6, 23, 9, 4), (6, 24, 6, 4),
(7, 25, 14, 4), (7, 26, 8, 4),
(8, 27, 10, 5), (8, 28, 16, 5), (8, 29, 19, 5), (8, 30, 12, 5),
(9, 31, 16, 5), (9, 32, 24, 5), (9, 33, 15, 5), (9, 34, 18, 5),
(10, 35, 20, 5), (10, 36, 30, 5), (10, 37, 25, 5), (10, 38, 18, 5),
(11, 39, 14, 5), (11, 40, 22, 5), (11, 41, 16, 5), (11, 42, 12, 5),
(12, 43, 12, 5), (12, 44, 18, 5), (12, 45, 14, 5), (12, 46, 10, 5),
(13, 47, 8, 4), (13, 48, 12, 4), (13, 49, 7, 4), (13, 50, 9, 4),
(14, 51, 14, 5), (14, 52, 19, 5), (14, 53, 13, 5), (14, 54, 11, 5),
(15, 55, 12, 5), (15, 56, 20, 5), (15, 57, 15, 5), (15, 58, 14, 5),
(16, 59, 15, 5), (16, 60, 22, 5), (16, 61, 16, 5), (16, 62, 13, 5),
(17, 63, 18, 5), (17, 64, 14, 5),
(18, 65, 20, 5), (18, 66, 15, 5),
(19, 67, 25, 5), (19, 68, 18, 5),
(20, 69, 22, 5), (20, 70, 16, 5),
(21, 71, 18, 5), (21, 72, 20, 5), (21, 73, 12, 5),
(22, 74, 24, 5), (22, 75, 16, 5),
(23, 76, 19, 5), (23, 77, 15, 5),
(24, 78, 17, 5), (24, 79, 13, 5);
