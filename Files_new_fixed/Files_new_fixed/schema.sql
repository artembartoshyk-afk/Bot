CREATE TABLE IF NOT EXISTS products (
    id SERIAL PRIMARY KEY,
    barcode VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    brand VARCHAR(120),
    image_path TEXT,
    weight_value NUMERIC(8,2),
    weight_unit VARCHAR(16),
    ingredients TEXT,
    proteins NUMERIC(8,2),
    fats NUMERIC(8,2),
    carbohydrates NUMERIC(8,2),
    kcal NUMERIC(8,2),
    kj NUMERIC(8,2),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode);
CREATE INDEX IF NOT EXISTS idx_products_brand ON products(brand);
CREATE INDEX IF NOT EXISTS idx_products_name ON products(name);

CREATE TABLE IF NOT EXISTS scan_history (
    id SERIAL PRIMARY KEY,
    telegram_id BIGINT NOT NULL,
    barcode VARCHAR(32),
    product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
    source VARCHAR(32) NOT NULL,
    success BOOLEAN NOT NULL DEFAULT FALSE,
    scanned_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_scan_history_telegram_id ON scan_history(telegram_id);
CREATE INDEX IF NOT EXISTS idx_scan_history_scanned_at ON scan_history(scanned_at);
