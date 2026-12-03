-- H5 小游戏模块，适用于 MySQL 5.7.44。
-- 在已有 wx_mini_user 表的数据库中执行。游戏目录与官方主题数据另行初始化。

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `game_catalog` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `code` VARCHAR(48) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT '稳定的游戏编码，如 2048',
  `name` VARCHAR(100) NOT NULL COMMENT '游戏名称',
  `cover_url` VARCHAR(500) DEFAULT NULL COMMENT '游戏封面地址',
  `is_enabled` TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '1上架 0下架',
  `sort` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '显示顺序，越小越靠前',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `revival` INT DEFAULT NULL COMMENT '游戏复活所需划水币',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_game_catalog_code` (`code`),
  KEY `idx_game_catalog_list` (`is_enabled`, `sort`, `id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='H5 游戏目录';

CREATE TABLE IF NOT EXISTS `game_asset` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `owner_user_id` BIGINT UNSIGNED DEFAULT NULL COMMENT '素材所属用户，NULL 为官方素材',
  `object_key` VARCHAR(512) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT '游戏图片在 COS 中的对象键',
  `mime_type` VARCHAR(64) CHARACTER SET ascii NOT NULL COMMENT '图片 MIME 类型',
  `byte_size` INT UNSIGNED NOT NULL COMMENT '文件大小，单位字节',
  `width` INT UNSIGNED NOT NULL COMMENT '图片宽度，单位像素',
  `height` INT UNSIGNED NOT NULL COMMENT '图片高度，单位像素',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_game_asset_object_key` (`object_key`),
  KEY `idx_game_asset_owner` (`owner_user_id`),
  CONSTRAINT `fk_game_asset_owner`
    FOREIGN KEY (`owner_user_id`) REFERENCES `wx_mini_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='小游戏图片素材';

CREATE TABLE IF NOT EXISTS `game_theme` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `game_id` BIGINT UNSIGNED NOT NULL COMMENT 'game_catalog.id',
  `owner_user_id` BIGINT UNSIGNED DEFAULT NULL COMMENT '主题所属用户，NULL 为官方主题',
  `code` VARCHAR(48) CHARACTER SET ascii COLLATE ascii_bin DEFAULT NULL COMMENT '官方主题固定编码，私人主题为 NULL',
  `name` VARCHAR(100) NOT NULL COMMENT '主题显示名称',
  `config_json` JSON NOT NULL COMMENT '主题配置，如 {"tiles":{"2":1,"4":2}}，值为 game_asset.id',
  `is_enabled` TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '1可用 0停用',
  `sort` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '显示顺序，越小越靠前',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_game_theme_code` (`game_id`, `code`),
  KEY `idx_game_theme_list` (`game_id`, `owner_user_id`, `is_enabled`, `sort`, `id`),
  KEY `idx_game_theme_owner` (`owner_user_id`),
  CONSTRAINT `fk_game_theme_game`
    FOREIGN KEY (`game_id`) REFERENCES `game_catalog` (`id`),
  CONSTRAINT `fk_game_theme_owner`
    FOREIGN KEY (`owner_user_id`) REFERENCES `wx_mini_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='小游戏官方主题与用户自定义主题';

CREATE TABLE IF NOT EXISTS `game_score_record` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `game_id` BIGINT UNSIGNED NOT NULL COMMENT 'game_catalog.id',
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT 'wx_mini_user.id',
  `run_id` CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT '单局 UUID，重试时沿用',
  `rules_version` SMALLINT UNSIGNED NOT NULL COMMENT '该局使用的游戏规则版本',
  `score` BIGINT NOT NULL COMMENT '单局最终分数',
  `finish_reason` VARCHAR(24) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT '如 game_over 无法继续、player_finished 主动结算、early_exit 提前结束',
  `duration_ms` INT UNSIGNED NOT NULL COMMENT '单局耗时，单位毫秒',
  `finished_at` DATETIME NOT NULL COMMENT '后端记录的结算时间，使用北京时间',
  `result_json` JSON NULL COMMENT '游戏专属结果，如 {"maxTile":2048,"moveCount":180}',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_game_score_record_run` (`user_id`, `game_id`, `run_id`),
  KEY `idx_game_score_record_history` (`user_id`, `game_id`, `finished_at`, `id`),
  KEY `idx_game_score_record_best` (`user_id`, `game_id`, `score`),
  KEY `idx_game_score_record_game` (`game_id`),
  CONSTRAINT `fk_game_score_record_game`
    FOREIGN KEY (`game_id`) REFERENCES `game_catalog` (`id`),
  CONSTRAINT `fk_game_score_record_user`
    FOREIGN KEY (`user_id`) REFERENCES `wx_mini_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='通用小游戏成绩，每位用户每局一条';

CREATE TABLE IF NOT EXISTS `game_web_ticket` (
  `token_hash` BINARY(32) NOT NULL COMMENT '票据的 SHA-256 原始字节',
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT '票据绑定的 wx_mini_user.id',
  `created_at` DATETIME NOT NULL COMMENT '签发时间，使用北京时间',
  `expires_at` DATETIME NOT NULL COMMENT '失效时间，使用北京时间',
  `used_at` DATETIME DEFAULT NULL COMMENT '核销时间，NULL 表示未使用',
  PRIMARY KEY (`token_hash`),
  KEY `idx_game_web_ticket_expiry` (`expires_at`),
  KEY `idx_game_web_ticket_user` (`user_id`),
  CONSTRAINT `fk_game_web_ticket_user`
    FOREIGN KEY (`user_id`) REFERENCES `wx_mini_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='小程序进入 H5 游戏的一次性票据';
