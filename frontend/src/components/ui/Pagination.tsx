/**
 * FloodCanTho UI 2.2
 * Controlled Pagination Component
 */

import {
    ChevronLeft,
    ChevronRight,
    ChevronsLeft,
    ChevronsRight,
  } from 'lucide-react';
  
  import { Button } from './Button';
  import { IconButton } from './IconButton';
  
  import '../../styles/collections.css';
  
  
  // ==================================================
  // 01. TYPES
  // ==================================================
  
  export interface PaginationProps {
  
    total: number;
  
    page: number;
  
    pageSize: number;
  
    onPageChange: (
      page: number,
      offset: number,
    ) => void;
  
    disabled?: boolean;
  
    showSummary?: boolean;
  
    showFirstLast?: boolean;
  
    itemLabel?: string;
  
    className?: string;
  
  }
  
  export type PaginationItem =
    | number
    | 'left-ellipsis'
    | 'right-ellipsis';
  
  
  // ==================================================
  // 02. PAGINATION UTILITIES
  // ==================================================
  
  export function getPageCount(
    total: number,
    pageSize: number,
  ): number {
  
    if (
      !Number.isSafeInteger(total) ||
      total < 0 ||
      !Number.isSafeInteger(pageSize) ||
      pageSize < 1
    ) {
      throw new RangeError(
        'Invalid pagination parameters'
      );
    }
  
    return Math.ceil(total / pageSize);
  }
  
  
  export function getPageOffset(
    page: number,
    pageSize: number,
  ): number {
  
    if (
      !Number.isSafeInteger(page) ||
      page < 1 ||
      !Number.isSafeInteger(pageSize) ||
      pageSize < 1
    ) {
      throw new RangeError(
        'Invalid page or page size'
      );
    }
  
    const offset = (page - 1) * pageSize;
  
    if (!Number.isSafeInteger(offset)) {
      throw new RangeError(
        'Pagination offset exceeds safe integer range'
      );
    }
  
    return offset;
  }
  
  
  export function buildPaginationItems(
    page: number,
    totalPages: number,
  ): PaginationItem[] {
  
    if (
      !Number.isSafeInteger(totalPages) ||
      totalPages < 0 ||
      !Number.isSafeInteger(page) ||
      page < 1
    ) {
      throw new RangeError(
        'Invalid pagination range'
      );
    }
  
    if (totalPages === 0) {
      return [];
    }
  
    const current = Math.min(
      page,
      totalPages,
    );
  
    if (totalPages <= 7) {
  
      return Array.from(
        { length: totalPages },
        (_, index) => index + 1,
      );
  
    }
  
    if (current <= 4) {
  
      return [
        1,
        2,
        3,
        4,
        5,
        'right-ellipsis',
        totalPages,
      ];
  
    }
  
    if (current >= totalPages - 3) {
  
      return [
        1,
        'left-ellipsis',
        totalPages - 4,
        totalPages - 3,
        totalPages - 2,
        totalPages - 1,
        totalPages,
      ];
  
    }
  
    return [
      1,
      'left-ellipsis',
      current - 1,
      current,
      current + 1,
      'right-ellipsis',
      totalPages,
    ];
  }
  
  
  // ==================================================
  // 03. COMPONENT
  // ==================================================
  
  export function Pagination({
    total,
    page,
    pageSize,
    onPageChange,
    disabled = false,
    showSummary = true,
    showFirstLast = true,
    itemLabel = 'kết quả',
    className = '',
  }: PaginationProps) {
  
    const totalPages = getPageCount(
      total,
      pageSize,
    );
  
    if (
      !Number.isSafeInteger(page) ||
      page < 1
    ) {
      throw new RangeError(
        'Invalid current page'
      );
    }
  
    const currentPage = Math.min(
      page,
      Math.max(1, totalPages),
    );
  
    const offset = getPageOffset(
      currentPage,
      pageSize,
    );
  
    const firstItem =
      total === 0 ? 0 : offset + 1;
  
    const lastItem = Math.min(
      offset + pageSize,
      total,
    );
  
    const items = buildPaginationItems(
      currentPage,
      totalPages,
    );
  
    const isFirst =
      currentPage <= 1;
  
    const isLast =
      totalPages === 0 ||
      currentPage >= totalPages;
  
    const navigate = (
      nextPage: number,
    ) => {
  
      if (
        disabled ||
        !Number.isSafeInteger(nextPage) ||
        nextPage < 1 ||
        nextPage > totalPages ||
        nextPage === currentPage
      ) {
        return;
      }
  
      onPageChange(
        nextPage,
        getPageOffset(
          nextPage,
          pageSize,
        ),
      );
  
    };
  
    const format = (value: number) =>
      value.toLocaleString('vi-VN');
  
    return (
      <nav
        aria-label="Điều hướng phân trang"
        className={[
          'fc-pagination',
          className,
        ].filter(Boolean).join(' ')}
      >
  
        {showSummary && (
          <p
            className="fc-pagination__summary"
            aria-live="polite"
          >
            {total === 0 ? (
              <>Không có {itemLabel}</>
            ) : (
              <>
                Hiển thị{' '}
                <strong>
                  {format(firstItem)}
                  {'–'}
                  {format(lastItem)}
                </strong>
                {' trên tổng số '}
                <strong>
                  {format(total)}
                </strong>
                {' '}
                {itemLabel}
              </>
            )}
          </p>
        )}
  
        {totalPages > 1 && (
          <div className="fc-pagination__controls">
  
            {showFirstLast && (
              <IconButton
                icon={<ChevronsLeft />}
                label="Trang đầu tiên"
                variant="outline"
                size="sm"
                disabled={disabled || isFirst}
                onClick={() => navigate(1)}
                className="fc-pagination__edge"
              />
            )}
  
            <IconButton
              icon={<ChevronLeft />}
              label="Trang trước"
              variant="outline"
              size="sm"
              disabled={disabled || isFirst}
              onClick={() =>
                navigate(currentPage - 1)
              }
            />
  
            {items.map((item) => {
  
              if (typeof item !== 'number') {
  
                return (
                  <span
                    key={item}
                    className="fc-pagination__ellipsis"
                    aria-hidden="true"
                  >
                    …
                  </span>
                );
  
              }
  
              const active =
                item === currentPage;
  
              return (
                <Button
                  key={item}
                  variant={
                    active
                      ? 'primary'
                      : 'ghost'
                  }
                  size="sm"
                  disabled={disabled}
                  aria-current={
                    active ? 'page' : undefined
                  }
                  aria-label={`Trang ${item}`}
                  className="fc-pagination__page"
                  onClick={() => navigate(item)}
                >
                  {format(item)}
                </Button>
              );
  
            })}
  
            <IconButton
              icon={<ChevronRight />}
              label="Trang tiếp theo"
              variant="outline"
              size="sm"
              disabled={disabled || isLast}
              onClick={() =>
                navigate(currentPage + 1)
              }
            />
  
            {showFirstLast && (
              <IconButton
                icon={<ChevronsRight />}
                label="Trang cuối cùng"
                variant="outline"
                size="sm"
                disabled={disabled || isLast}
                onClick={() =>
                  navigate(totalPages)
                }
                className="fc-pagination__edge"
              />
            )}
  
          </div>
        )}
  
      </nav>
    );
  }
  
  export default Pagination;
  