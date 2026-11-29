-- Run once on an existing database before seeding the Manager demo account.
USE auth_db;

ALTER TABLE users
  MODIFY COLUMN role ENUM('CUSTOMER', 'MANAGER', 'ADMIN')
  NOT NULL DEFAULT 'CUSTOMER';
