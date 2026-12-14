/**
 * FloodCanTho UI 2.2
 * Development-only Design System Showcase
 */

import { useEffect, useState } from 'react';

import {
  Waves,
  Sun,
  Moon,
  Mail,
  UserRound,
  Check,
  Plus,
  Settings,
  MapPin,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';

import {
  Button,
  IconButton,
  Input,
  PasswordInput,
  Textarea,
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
  Badge,
  ReportStatusBadge,
  RoleBadge,
  AccountStatusBadge,
  VideoStatusBadge,
  Alert,
  Spinner,
  LoadingState,
  Skeleton,
  Modal,
  ConfirmDialog,
  EmptyState,
  Pagination,
  type ButtonVariant,
} from '../../components/ui';

import '../../styles/showcase.css';

const BUTTON_VARIANTS: ButtonVariant[] = [
  'primary',
  'secondary',
  'outline',
  'ghost',
  'success',
  'danger',
];

const PAGE_SIZE = 20;
const TOTAL_ITEMS = 128;

export default function DesignSystemPage() {

  const [dark, setDark] = useState(false);

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [description, setDescription] = useState('');

  const [showAlert, setShowAlert] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const [feedback, setFeedback] = useState('');

  const [page, setPage] = useState(1);

  const [paginationDisabled, setPaginationDisabled] =
    useState(false);

  // Apply the theme to the root element so that
  // native dialog portals inherit the same theme.

  useEffect(() => {

    const root = document.documentElement;

    const previousDark =
      root.classList.contains('dark');

    root.classList.toggle('dark', dark);

    return () => {
      root.classList.toggle('dark', previousDark);
    };

  }, [dark]);

  const offset = (page - 1) * PAGE_SIZE;

  const firstItem = offset + 1;

  const lastItem = Math.min(
    offset + PAGE_SIZE,
    TOTAL_ITEMS,
  );

  const testFeedback = (message: string) => {
    setFeedback(message);
    setShowAlert(true);
  };

  return (

    <div className="fc-showcase">

      {/* PAGE HEADER */}

      <header className="fc-showcase__header">

        <div className="fc-showcase__brand">

          <div className="fc-showcase__logo">
            <Waves aria-hidden="true" />
          </div>

          <div>
            <strong>FloodCanTho</strong>
            <p>Component Library / Development</p>
          </div>

        </div>

        <div className="fc-showcase__actions">

          <Button
            variant="outline"
            leftIcon={dark ? <Sun /> : <Moon />}
            onClick={() => setDark(value => !value)}
          >
            {dark ? 'Light Mode' : 'Dark Mode'}
          </Button>

          <a
            href="/"
            className="fc-showcase__home-link"
          >
            Về trang chính
          </a>

        </div>

      </header>

      <main className="fc-showcase__main">

        {/* INTRODUCTION */}

        <section className="fc-showcase__intro">

          <Badge variant="primary">
            UI 2.2 — Development Only
          </Badge>

          <h1>Design System</h1>

          <p>
            Bộ thư viện giao diện thống nhất
            cho hệ thống FloodCanTho.
            Kiểm tra Component, trạng thái tương tác
            và khả năng hiển thị trên nhiều thiết bị.
          </p>

          <Alert variant="info" title="Môi trường kiểm thử">
            Toàn bộ dữ liệu trên trang này là dữ liệu
            minh họa. Không gửi yêu cầu thay đổi
            dữ liệu tới Backend.
          </Alert>

        </section>

        {/* 01. BUTTONS */}

        <Card>

          <CardHeader divider>
            <CardTitle as="h2">
              01. Button & IconButton
            </CardTitle>
            <CardDescription>
              Biến thể, kích thước và trạng thái.
            </CardDescription>
          </CardHeader>

          <CardContent>

            <div className="fc-showcase__row">

              {BUTTON_VARIANTS.map(variant => (

                <Button
                  key={variant}
                  variant={variant}
                  onClick={() => testFeedback(
                    `Button ${variant} hoạt động.`
                  )}
                >
                  {variant}
                </Button>

              ))}

            </div>

            <div className="fc-showcase__row">

              <Button size="sm">Small</Button>
              <Button size="md">Medium</Button>
              <Button size="lg">Large</Button>

              <Button disabled>
                Disabled
              </Button>

              <Button loading loadingText="Đang xử lý">
                Loading
              </Button>

            </div>

            <div className="fc-showcase__row">

              <Button leftIcon={<Plus />}>
                Tạo báo cáo
              </Button>

              <Button
                variant="success"
                leftIcon={<Check />}
              >
                Phê duyệt
              </Button>

              <IconButton
                variant="outline"
                icon={<Settings />}
                label="Cài đặt kiểm thử"
                onClick={() => testFeedback(
                  'IconButton hoạt động.'
                )}
              />

              <IconButton
                icon={<RefreshCw />}
                label="Làm mới kiểm thử"
                loading
              />

            </div>

          </CardContent>

        </Card>

        {/* 02. FORM COMPONENTS */}

        <Card>

          <CardHeader divider>
            <CardTitle as="h2">
              02. Form Components
            </CardTitle>
            <CardDescription>
              Input, PasswordInput và Textarea.
            </CardDescription>
          </CardHeader>

          <CardContent>

            <div className="fc-showcase__grid">

              <Input
                label="Họ và tên"
                placeholder="Nhập họ và tên"
                required
                leftIcon={<UserRound />}
                value={name}
                onChange={event =>
                  setName(event.currentTarget.value)
                }
              />

              <Input
                label="Địa chỉ email"
                type="email"
                required
                placeholder="example@gmail.com"
                leftIcon={<Mail />}
                value={email}
                onChange={event =>
                  setEmail(event.currentTarget.value)
                }
              />

              <PasswordInput
                label="Mật khẩu kiểm thử"
                placeholder="Không nhập mật khẩu thật"
                autoComplete="new-password"
                value={password}
                onChange={event =>
                  setPassword(event.currentTarget.value)
                }
                hint="Kiểm tra chức năng hiện và ẩn mật khẩu."
              />

              <Input
                label="Trường có lỗi"
                defaultValue="invalid-email"
                error="Địa chỉ email không hợp lệ."
                leftIcon={<Mail />}
              />

              <Input
                label="Trường bị vô hiệu hóa"
                value="Không thể chỉnh sửa"
                disabled
              />

              <Input
                label="Vai trò tài khoản"
                value="Thành viên"
                readOnly
              />

            </div>

            <div className="fc-showcase__field">

              <Textarea
                label="Mô tả báo cáo"
                placeholder="Nhập nội dung kiểm thử..."
                hint="Tối đa 2000 ký tự."
                maxLength={2000}
                rows={4}
                showCount
                value={description}
                onChange={event =>
                  setDescription(event.currentTarget.value)
                }
              />

            </div>

          </CardContent>

        </Card>

        {/* 03. CARDS AND BADGES */}

        <Card>

          <CardHeader divider>
            <CardTitle as="h2">
              03. Card & Badge
            </CardTitle>
          </CardHeader>

          <CardContent>

            <div className="fc-showcase__grid">

              <Card variant="outlined">

                <CardHeader
                  icon={<MapPin />}
                  action={
                    <ReportStatusBadge status="pending" />
                  }
                >
                  <CardTitle>
                    Báo cáo minh họa
                  </CardTitle>

                  <CardDescription>
                    Đường Nguyễn Văn Cừ
                  </CardDescription>
                </CardHeader>

                <CardContent>
                  Độ sâu ghi nhận minh họa: 35 cm.
                </CardContent>

                <CardFooter>
                  <span>Mã mẫu: #001</span>

                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setModalOpen(true)}
                  >
                    Chi tiết
                  </Button>
                </CardFooter>

              </Card>

              <Card variant="elevated">

                <CardTitle>
                  Trạng thái kiểm duyệt
                </CardTitle>

                <div className="fc-showcase__row">
                  <ReportStatusBadge status="pending" />

                  <ReportStatusBadge status="approved" />

                  <ReportStatusBadge status="rejected" />

                  <ReportStatusBadge
                    status="approved"
                    isHidden
                  />
                </div>

              </Card>

              <Card variant="muted">

                <CardTitle>
                  Vai trò tài khoản
                </CardTitle>

                <div className="fc-showcase__row">
                  <RoleBadge role="member" />
                  <RoleBadge role="moderator" />
                  <RoleBadge role="super_admin" />
                </div>

              </Card>

              <Card variant="default">

                <CardTitle>
                  Trạng thái hoạt động
                </CardTitle>

                <div className="fc-showcase__row">

                  <AccountStatusBadge isActive />

                  <AccountStatusBadge isActive={false} />

                  <VideoStatusBadge isActive />

                  <VideoStatusBadge isActive={false} />

                </div>

              </Card>

            </div>

          </CardContent>

        </Card>

        {/* 04. FEEDBACK */}

        <Card>

          <CardHeader divider>
            <CardTitle as="h2">
              04. Alert & Loading
            </CardTitle>
          </CardHeader>

          <CardContent>

            <div className="fc-showcase__stack">

              {showAlert ? (

                <Alert
                  variant="success"
                  title="Thông báo kiểm thử"
                  onDismiss={() => setShowAlert(false)}
                >
                  {feedback ||
                    'Component Alert đang hoạt động.'}
                </Alert>

              ) : (

                <Button
                  variant="outline"
                  onClick={() => setShowAlert(true)}
                >
                  Hiện lại thông báo
                </Button>

              )}

              <Alert variant="warning" title="Chờ duyệt">
                Báo cáo mẫu đang chờ kiểm duyệt.
              </Alert>

              <Alert variant="danger" title="Lỗi minh họa">
                Đây là thông báo lỗi dùng để kiểm thử.
              </Alert>

              <Alert variant="info" title="Thông tin khoa học">
                Kết quả ML dựa trên dữ liệu mô phỏng,
                không phải dự báo ngập theo thời gian thực.
              </Alert>

              <Alert variant="neutral" title="Thông báo">
                Trạng thái thông tin trung tính.
              </Alert>

            </div>

            <div className="fc-showcase__row">

              <Spinner size="xs" />
              <Spinner size="sm" />
              <Spinner size="md" />
              <Spinner size="lg" />
              <Spinner size="xl" />

            </div>

            <div className="fc-showcase__grid">

              <Card variant="outlined">

                <LoadingState
                  title="Đang tải dữ liệu"
                  description="Trạng thái tải minh họa."
                />

              </Card>

              <Card
                variant="outlined"
                aria-label="Mẫu skeleton"
              >

                <div className="fc-showcase__row">

                  <Skeleton variant="circle" />

                  <div className="fc-showcase__flex">

                    <Skeleton variant="text" width="70%" />

                    <Skeleton variant="text" width="45%" />

                  </div>

                </div>

                <Skeleton height={100} />

                <Skeleton variant="text" width="90%" />

              </Card>

            </div>

          </CardContent>

        </Card>

        {/* 05. MODALS */}

        <Card>

          <CardHeader divider>
            <CardTitle as="h2">
              05. Modal & ConfirmDialog
            </CardTitle>
          </CardHeader>

          <CardContent>

            <div className="fc-showcase__row">

              <Button
                onClick={() => setModalOpen(true)}
              >
                Mở Modal
              </Button>

              <Button
                variant="danger"
                leftIcon={<ShieldAlert />}
                onClick={() => setConfirmOpen(true)}
              >
                Kiểm thử xác nhận
              </Button>

            </div>

          </CardContent>

        </Card>

        {/* 06. COLLECTIONS */}

        <Card>

          <CardHeader divider>
            <CardTitle as="h2">
              06. EmptyState & Pagination
            </CardTitle>
          </CardHeader>

          <CardContent>

            <div className="fc-showcase__grid">

              <Card variant="outlined">

                <EmptyState
                  variant="empty"
                  compact
                  action={
                    <Button
                      size="sm"
                      onClick={() => testFeedback(
                        'EmptyState action hoạt động.'
                      )}
                    >
                      Tạo báo cáo
                    </Button>
                  }
                />

              </Card>

              <Card variant="outlined">
                <EmptyState variant="search" compact />
              </Card>

              <Card variant="outlined">
                <EmptyState variant="error" compact />
              </Card>

              <Card variant="outlined">
                <EmptyState variant="forbidden" compact />
              </Card>

            </div>

            <div className="fc-showcase__pagination">

              <p>
                Trang hiện tại: {page}
                {' | '}
                Limit: {PAGE_SIZE}
                {' | '}
                Offset: {offset}
              </p>

              <p>
                Phạm vi dữ liệu:
                {' '}{firstItem}–{lastItem}
              </p>

              <Pagination
                total={TOTAL_ITEMS}
                page={page}
                pageSize={PAGE_SIZE}
                itemLabel="báo cáo"
                disabled={paginationDisabled}
                onPageChange={(nextPage) => {
                  setPage(nextPage);
                }}
              />

              <Button
                variant="outline"
                size="sm"
                aria-pressed={paginationDisabled}
                onClick={() =>
                  setPaginationDisabled(value => !value)
                }
              >
                {paginationDisabled
                  ? 'Mở khóa phân trang'
                  : 'Khóa phân trang'}
              </Button>

            </div>

          </CardContent>

        </Card>

        {/* NATIVE MODAL */}

        <Modal
          open={modalOpen}
          onClose={() => setModalOpen(false)}
          title="Chi tiết báo cáo minh họa"
          description="Kiểm tra hoạt động của native dialog."
          icon={<MapPin />}
          size="md"
          footer={
            <Button
              onClick={() => setModalOpen(false)}
            >
              Đóng hộp thoại
            </Button>
          }
        >
          <div className="fc-showcase__stack">

            <p>
              Thử nhấn Escape, Tab và Shift + Tab.
              Khi đóng, focus cần trở về nút mở hộp thoại.
            </p>

            <Input
              label="Trường kiểm thử focus"
              placeholder="Nhập nội dung bất kỳ"
            />

          </div>
        </Modal>

        {/* CONFIRMATION DIALOG */}

        <ConfirmDialog
          open={confirmOpen}
          onClose={() => setConfirmOpen(false)}
          title="Khóa tài khoản minh họa"
          description="Không thay đổi tài khoản thực tế."
          variant="danger"
          confirmText="Xác nhận"
          reason={{
            label: 'Lý do thực hiện',
            required: true,
            minLength: 5,
            maxLength: 500,
          }}
          onConfirm={async () => {

            // Simulate an asynchronous operation.
            // No HTTP request is performed.

            await new Promise<void>(resolve => {
              window.setTimeout(resolve, 1000);
            });

            setConfirmOpen(false);

            testFeedback(
              'Xác nhận minh họa thành công. Không có dữ liệu thực tế bị thay đổi.'
            );

          }}
        >
          <p>
            Kiểm tra lý do bắt buộc, trạng thái loading
            và khả năng ngăn xác nhận nhiều lần.
          </p>
        </ConfirmDialog>

      </main>

      <footer className="fc-showcase__footer">
        FloodCanTho UI 2.2 · Development Component Library
      </footer>

    </div>

  );
}
