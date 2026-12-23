USE smart_campus;

CREATE TABLE IF NOT EXISTS WORKER_SERVICE_SKILL (
    worker_id INT NOT NULL,
    service_skill VARCHAR(100) NOT NULL,
    PRIMARY KEY (worker_id, service_skill),
    CONSTRAINT fk_worker_service_skill_worker
        FOREIGN KEY (worker_id) REFERENCES `USER` (user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS WORKER_REGISTRATION_SERVICE_SKILL (
    registration_id INT NOT NULL,
    service_skill VARCHAR(100) NOT NULL,
    PRIMARY KEY (registration_id, service_skill),
    CONSTRAINT fk_worker_registration_skill_registration
        FOREIGN KEY (registration_id) REFERENCES WORKER_REGISTRATION (registration_id) ON DELETE CASCADE
);
