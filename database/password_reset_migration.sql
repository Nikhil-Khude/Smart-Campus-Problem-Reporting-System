USE smart_campus;

CREATE TABLE IF NOT EXISTS PASSWORD_RESET_TOKEN (
    reset_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    token_hash CHAR(64) NOT NULL UNIQUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    used_at DATETIME NULL,
    CONSTRAINT fk_password_reset_user FOREIGN KEY (user_id) REFERENCES `USER` (user_id) ON DELETE CASCADE,
    INDEX idx_password_reset_user_created (user_id, created_at),
    INDEX idx_password_reset_expires (expires_at)
);
