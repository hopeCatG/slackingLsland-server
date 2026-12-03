-- 娃娃合成屋的游戏目录和官方主题，适用于 MySQL 5.7.44。
-- 在已有 game_catalog、game_asset 和 game_theme 的数据库中执行。
-- 默认关闭划水币复活。首次导入前可将游戏行的 NULL 改为所需的正整数。
SET NAMES utf8mb4;

START TRANSACTION;

INSERT INTO `game_catalog` (`code`, `name`, `sort`, `revival`)
VALUES (_ascii'doll_merge' COLLATE ascii_bin, '娃娃合成屋', 20, NULL)
ON DUPLICATE KEY UPDATE `code` = VALUES(`code`);

-- builtin/ 路径由服务端解析成 H5 构建包中的 ./game-assets/ 资源地址。
INSERT INTO `game_asset` (`owner_user_id`, `object_key`, `mime_type`, `byte_size`, `width`, `height`) VALUES
  (NULL, 'builtin/doll_merge/plush/1.jpg', 'image/jpeg', 5054, 192, 192),
  (NULL, 'builtin/doll_merge/plush/2.jpg', 'image/jpeg', 7012, 192, 192),
  (NULL, 'builtin/doll_merge/plush/3.jpg', 'image/jpeg', 6681, 192, 192),
  (NULL, 'builtin/doll_merge/plush/4.jpg', 'image/jpeg', 6359, 192, 192),
  (NULL, 'builtin/doll_merge/plush/5.jpg', 'image/jpeg', 6862, 192, 192),
  (NULL, 'builtin/doll_merge/plush/6.jpg', 'image/jpeg', 6402, 192, 192),
  (NULL, 'builtin/doll_merge/plush/7.jpg', 'image/jpeg', 6939, 192, 192),
  (NULL, 'builtin/doll_merge/plush/8.jpg', 'image/jpeg', 7392, 192, 192),
  (NULL, 'builtin/doll_merge/plush/9.jpg', 'image/jpeg', 5987, 192, 192),
  (NULL, 'builtin/doll_merge/plush/10.jpg', 'image/jpeg', 8358, 192, 192),
  (NULL, 'builtin/doll_merge/sweets/1.jpg', 'image/jpeg', 8395, 192, 192),
  (NULL, 'builtin/doll_merge/sweets/2.jpg', 'image/jpeg', 7002, 192, 192),
  (NULL, 'builtin/doll_merge/sweets/3.jpg', 'image/jpeg', 6920, 192, 192),
  (NULL, 'builtin/doll_merge/sweets/4.jpg', 'image/jpeg', 8885, 192, 192),
  (NULL, 'builtin/doll_merge/sweets/5.jpg', 'image/jpeg', 7304, 192, 192),
  (NULL, 'builtin/doll_merge/sweets/6.jpg', 'image/jpeg', 7410, 192, 192),
  (NULL, 'builtin/doll_merge/sweets/7.jpg', 'image/jpeg', 9062, 192, 192),
  (NULL, 'builtin/doll_merge/sweets/8.jpg', 'image/jpeg', 8708, 192, 192),
  (NULL, 'builtin/doll_merge/sweets/9.jpg', 'image/jpeg', 8928, 192, 192),
  (NULL, 'builtin/doll_merge/sweets/10.jpg', 'image/jpeg', 8411, 192, 192)
ON DUPLICATE KEY UPDATE `object_key` = VALUES(`object_key`);

-- 通过稳定对象键读取各库实际分配的素材 ID。新主题映射 1 到 10 级。
INSERT INTO `game_theme` (`game_id`, `owner_user_id`, `code`, `name`, `config_json`, `sort`)
SELECT catalog.id, NULL, templates.theme_code, templates.theme_name,
       JSON_OBJECT('tiles', JSON_OBJECTAGG(CAST(levels.doll_level AS CHAR), asset.id)),
       templates.display_order
FROM `game_catalog` AS catalog
CROSS JOIN (
  SELECT 'plush' AS theme_code, '毛绒动物' AS theme_name, 10 AS display_order
  UNION ALL SELECT 'sweets', '甜点布偶', 20
) AS templates
CROSS JOIN (
  SELECT 1 AS doll_level
  UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5
  UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9 UNION ALL SELECT 10
) AS levels
JOIN `game_asset` AS asset ON asset.owner_user_id IS NULL
  AND asset.object_key = CONVERT(
    CONCAT('builtin/doll_merge/', templates.theme_code, '/', levels.doll_level, '.jpg')
    USING ascii
  ) COLLATE ascii_bin
WHERE catalog.code = _ascii'doll_merge' COLLATE ascii_bin
GROUP BY catalog.id, templates.theme_code, templates.theme_name, templates.display_order
HAVING COUNT(*) = 10
ON DUPLICATE KEY UPDATE `config_json` = CASE
  WHEN `game_theme`.`owner_user_id` IS NULL
    THEN JSON_SET(`game_theme`.`config_json`, '$.tiles', JSON_EXTRACT(VALUES(`config_json`), '$.tiles'))
  ELSE `game_theme`.`config_json`
END;

COMMIT;
