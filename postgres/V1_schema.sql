CREATE TABLE category (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);


CREATE TABLE product (
    id BIGSERIAL PRIMARY KEY,
    category_id BIGINT NOT NULL,
    sku VARCHAR(100) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    modified_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_product_category
        FOREIGN KEY (category_id)
        REFERENCES category(id)
);


CREATE TABLE supplier (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    tax_number VARCHAR(50) UNIQUE,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    modified_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE storage (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    address VARCHAR(500) NOT NULL
);


CREATE TABLE operation_type (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(50) NOT NULL UNIQUE
);


-- Warehouse operations

CREATE TABLE storage_operation (
    id BIGSERIAL PRIMARY KEY,
    operation_type_id BIGINT NOT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_storage_operation_type
        FOREIGN KEY (operation_type_id)
        REFERENCES operation_type(id)
);


CREATE TABLE receipt (
    operation_id BIGINT PRIMARY KEY,
    supplier_id BIGINT NOT NULL,
    storage_id BIGINT NOT NULL,
    received_at TIMESTAMP NOT NULL,

    CONSTRAINT fk_receipt_operation
        FOREIGN KEY (operation_id)
        REFERENCES storage_operation(id),

    CONSTRAINT fk_receipt_supplier
        FOREIGN KEY (supplier_id)
        REFERENCES supplier(id),

    CONSTRAINT fk_receipt_storage
        FOREIGN KEY (storage_id)
        REFERENCES storage(id)
);


CREATE TABLE shipment (
    operation_id BIGINT PRIMARY KEY,
    storage_id BIGINT NOT NULL,
    shipped_at TIMESTAMP NOT NULL,

    CONSTRAINT fk_shipment_operation
        FOREIGN KEY (operation_id)
        REFERENCES storage_operation(id),

    CONSTRAINT fk_shipment_storage
        FOREIGN KEY (storage_id)
        REFERENCES storage(id)
);


CREATE TABLE transfer (
    operation_id BIGINT PRIMARY KEY,
    source_storage_id BIGINT NOT NULL,
    destination_storage_id BIGINT NOT NULL,
    transferred_at TIMESTAMP NOT NULL,

    CONSTRAINT fk_transfer_operation
        FOREIGN KEY (operation_id)
        REFERENCES storage_operation(id),

    CONSTRAINT fk_transfer_source_storage
        FOREIGN KEY (source_storage_id)
        REFERENCES storage(id),

    CONSTRAINT fk_transfer_destination_storage
        FOREIGN KEY (destination_storage_id)
        REFERENCES storage(id),

    CONSTRAINT chk_transfer_different_storages
        CHECK (source_storage_id <> destination_storage_id)
);

-- Operation items

CREATE TABLE operation_item (
    id BIGSERIAL PRIMARY KEY,
    operation_id BIGINT NOT NULL,
    product_id BIGINT NOT NULL,

    quantity NUMERIC(14, 3) NOT NULL,
    unit_price NUMERIC(14, 2),

    CONSTRAINT fk_operation_item_operation
        FOREIGN KEY (operation_id)
        REFERENCES storage_operation(id),

    CONSTRAINT fk_operation_item_product
        FOREIGN KEY (product_id)
        REFERENCES product(id),

    CONSTRAINT chk_operation_item_quantity
        CHECK (quantity > 0),

    CONSTRAINT chk_operation_item_unit_price
        CHECK (unit_price IS NULL OR unit_price >= 0)
);



CREATE TABLE inventory_balance (
    storage_id BIGINT NOT NULL,
    product_id BIGINT NOT NULL,

    quantity NUMERIC(14, 3) NOT NULL DEFAULT 0,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (storage_id, product_id),

    CONSTRAINT fk_inventory_balance_storage
        FOREIGN KEY (storage_id)
        REFERENCES storage(id),

    CONSTRAINT fk_inventory_balance_product
        FOREIGN KEY (product_id)
        REFERENCES product(id),

    CONSTRAINT chk_inventory_balance_quantity
        CHECK (quantity >= 0)
);



-- Indexes

CREATE INDEX idx_product_category
    ON product(category_id);

CREATE INDEX idx_storage_operation_type
    ON storage_operation(operation_type_id);

CREATE INDEX idx_receipt_supplier
    ON receipt(supplier_id);

CREATE INDEX idx_receipt_storage
    ON receipt(storage_id);

CREATE INDEX idx_shipment_storage
    ON shipment(storage_id);

CREATE INDEX idx_transfer_source_storage
    ON transfer(source_storage_id);

CREATE INDEX idx_transfer_destination_storage
    ON transfer(destination_storage_id);

CREATE INDEX idx_operation_item_operation
    ON operation_item(operation_id);

CREATE INDEX idx_operation_item_product
    ON operation_item(product_id);