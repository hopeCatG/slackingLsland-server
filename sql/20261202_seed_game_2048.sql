-- 初始化 2048 与三套官方主题，适用于 MySQL 5.7.44。
-- 先建 game_ 表。重复执行会把 cats 和 cupcakes 的方块映射同步为 COS 素材。
SET NAMES utf8mb4;

START TRANSACTION;

INSERT INTO `game_catalog` (`code`, `name`, `sort`)
VALUES ('2048', '2048', 10)
ON DUPLICATE KEY UPDATE `code` = VALUES(`code`);

-- 官方图片位于 COS 的 game-assets/2048/ 目录。object_key 存储桶内路径，由后端生成访问地址。
INSERT INTO `game_asset` (`owner_user_id`, `object_key`, `mime_type`, `byte_size`, `width`, `height`) VALUES
  (NULL, 'game-assets/2048/cupcakes/2.jpg', 'image/jpeg', 7589, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/4.jpg', 'image/jpeg', 9361, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/8.jpg', 'image/jpeg', 8137, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/16.jpg', 'image/jpeg', 10127, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/32.jpg', 'image/jpeg', 9794, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/64.jpg', 'image/jpeg', 9608, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/128.jpg', 'image/jpeg', 10592, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/256.jpg', 'image/jpeg', 10879, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/512.jpg', 'image/jpeg', 10957, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/1024.jpg', 'image/jpeg', 10414, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/2048.jpg', 'image/jpeg', 9970, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/4096.jpg', 'image/jpeg', 10228, 192, 192),
  (NULL, 'game-assets/2048/cupcakes/8192.jpg', 'image/jpeg', 9737, 192, 192),
  (NULL, 'game-assets/2048/cats/2.jpg', 'image/jpeg', 9518, 192, 192),
  (NULL, 'game-assets/2048/cats/4.jpg', 'image/jpeg', 9388, 192, 192),
  (NULL, 'game-assets/2048/cats/8.jpg', 'image/jpeg', 9967, 192, 192),
  (NULL, 'game-assets/2048/cats/16.jpg', 'image/jpeg', 7054, 192, 192),
  (NULL, 'game-assets/2048/cats/32.jpg', 'image/jpeg', 9809, 192, 192),
  (NULL, 'game-assets/2048/cats/64.jpg', 'image/jpeg', 7953, 192, 192),
  (NULL, 'game-assets/2048/cats/128.jpg', 'image/jpeg', 10965, 192, 192),
  (NULL, 'game-assets/2048/cats/256.jpg', 'image/jpeg', 10286, 192, 192),
  (NULL, 'game-assets/2048/cats/512.jpg', 'image/jpeg', 8608, 192, 192),
  (NULL, 'game-assets/2048/cats/1024.jpg', 'image/jpeg', 10034, 192, 192),
  (NULL, 'game-assets/2048/cats/2048.jpg', 'image/jpeg', 11498, 192, 192),
  (NULL, 'game-assets/2048/cats/4096.jpg', 'image/jpeg', 9121, 192, 192),
  (NULL, 'game-assets/2048/cats/8192.jpg', 'image/jpeg', 9510, 192, 192)
ON DUPLICATE KEY UPDATE `object_key` = VALUES(`object_key`);

INSERT INTO `game_theme` (`game_id`, `owner_user_id`, `code`, `name`, `config_json`, `sort`)
SELECT catalog.id, NULL, 'classic', '经典数字', JSON_OBJECT('tiles', JSON_OBJECT()), 10
FROM `game_catalog` AS catalog
WHERE catalog.code = _ascii'2048' COLLATE ascii_bin
ON DUPLICATE KEY UPDATE `code` = VALUES(`code`);

-- 按完整对象键匹配 13 个等级，再用查到的素材 ID 构建映射。
-- 已存在的官方主题保留原 ID、名称和设置，只同步 tiles，用户模板不在更新范围。
-- object_key 和 game_catalog.code 使用 ascii_bin，比较时显式统一右侧表达式的字符集。
INSERT INTO `game_theme` (`game_id`, `owner_user_id`, `code`, `name`, `config_json`, `sort`)
SELECT catalog.id, NULL, templates.theme_code, templates.theme_name,
       JSON_OBJECT('tiles', JSON_OBJECTAGG(CAST(levels.tile_value AS CHAR), asset.id)),
       templates.display_order
FROM `game_catalog` AS catalog
CROSS JOIN (
  SELECT 'cupcakes' AS theme_code, '纸杯蛋糕' AS theme_name, 20 AS display_order
  UNION ALL SELECT 'cats', '猫猫', 30
) AS templates
CROSS JOIN (
  SELECT 2 AS tile_value
  UNION ALL SELECT 4 UNION ALL SELECT 8 UNION ALL SELECT 16
  UNION ALL SELECT 32 UNION ALL SELECT 64 UNION ALL SELECT 128
  UNION ALL SELECT 256 UNION ALL SELECT 512 UNION ALL SELECT 1024
  UNION ALL SELECT 2048 UNION ALL SELECT 4096 UNION ALL SELECT 8192
) AS levels
JOIN `game_asset` AS asset ON asset.owner_user_id IS NULL
  AND asset.object_key = CONVERT(
    CONCAT('game-assets/2048/', templates.theme_code, '/', levels.tile_value, '.jpg')
    USING ascii
  ) COLLATE ascii_bin
WHERE catalog.code = _ascii'2048' COLLATE ascii_bin
GROUP BY catalog.id, templates.theme_code, templates.theme_name, templates.display_order
HAVING COUNT(*) = 13
ON DUPLICATE KEY UPDATE `config_json` = CASE
  WHEN `game_theme`.`owner_user_id` IS NULL
    THEN JSON_SET(`game_theme`.`config_json`, '$.tiles', JSON_EXTRACT(VALUES(`config_json`), '$.tiles'))
  ELSE `game_theme`.`config_json`
END;

COMMIT;
