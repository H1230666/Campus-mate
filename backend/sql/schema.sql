-- Campus-mate v0.2 数据库初始化脚本（MySQL 8.0+，utf8mb4）
-- 用法：
--   mysql -u root -p < backend/sql/schema.sql
-- 应用侧只需配置：
--   DATABASE_URL=mysql+pymysql://<username>:<password>@127.0.0.1:3306/campus_mate?charset=utf8mb4

CREATE DATABASE IF NOT EXISTS campus_mate
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE campus_mate;

-- 邀约主表
CREATE TABLE IF NOT EXISTS invitation (
  id                INT           NOT NULL AUTO_INCREMENT COMMENT '主键 id',
  title             VARCHAR(200)  NOT NULL COMMENT '标题（HTML 转义后存储，原始 4-30 字）',
  type              VARCHAR(16)   NOT NULL COMMENT '搭子类型：study/sport/food/travel/other',
  location          VARCHAR(320)  NOT NULL COMMENT '集合地点（HTML 转义后存储，原始 2-50 字）',
  start_time        DATETIME      NOT NULL COMMENT '开始时间（UTC）',
  current_count     INT           NOT NULL DEFAULT 1 COMMENT '当前人数',
  max_count         INT           NOT NULL COMMENT '人数上限',
  status            VARCHAR(16)   NOT NULL DEFAULT 'recruiting' COMMENT '状态：recruiting/full',
  publisher_id      INT           NOT NULL COMMENT '发布者 id',
  description       TEXT          NULL COMMENT '补充说明',
  client_request_id VARCHAR(64)   NULL COMMENT '客户端幂等键',
  created_at        DATETIME      NOT NULL COMMENT '创建时间',
  updated_at        DATETIME      NOT NULL COMMENT '更新时间',
  PRIMARY KEY (id),
  UNIQUE KEY uq_invitation_request (publisher_id, client_request_id),
  KEY ix_invitation_type (type),
  KEY ix_invitation_status (status),
  KEY ix_invitation_publisher (publisher_id),
  KEY ix_invitation_created (created_at),
  KEY ix_invitation_plaza (status, type, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='搭子邀约';

-- 用户草稿表（一个用户可有多份草稿）
CREATE TABLE IF NOT EXISTS invitation_draft (
  id           INT         NOT NULL AUTO_INCREMENT COMMENT '主键 id',
  publisher_id INT         NOT NULL COMMENT '草稿归属人',
  title        VARCHAR(200) NULL COMMENT '标题（HTML 转义后存储）',
  type         VARCHAR(16) NULL COMMENT '搭子类型',
  location     VARCHAR(320) NULL COMMENT '集合地点（HTML 转义后存储）',
  start_time   DATETIME    NULL COMMENT '开始时间（UTC）',
  max_count    INT         NULL COMMENT '人数上限',
  description  TEXT        NULL COMMENT '补充说明',
  created_at   DATETIME    NOT NULL COMMENT '创建时间',
  updated_at   DATETIME    NOT NULL COMMENT '更新时间',
  PRIMARY KEY (id),
  KEY ix_draft_publisher (publisher_id),
  KEY ix_draft_updated (updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户草稿';

-- 可选：首次启动时由应用写入 8 条演示邀约；也可手动执行以下语句
-- INSERT INTO invitation (title, type, location, start_time, current_count, max_count, status, publisher_id, description, created_at, updated_at)
-- VALUES ('图书馆自习搭子', 'study', '图书馆三楼自习区', UTC_TIMESTAMP(), 2, 4, 'recruiting', 101, '一起备考六级', UTC_TIMESTAMP(), UTC_TIMESTAMP());
