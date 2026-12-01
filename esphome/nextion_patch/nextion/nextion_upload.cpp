#include "nextion.h"

#ifdef USE_NEXTION_TFT_UPLOAD

#include "esphome/core/application.h"

namespace esphome::nextion {

ESPHOME_LOG_TAG(TAG, "nextion.upload");

bool Nextion::upload_end_(bool successful) {
  if (successful) {
    ESP_LOGD(TAG, "Upload successful");
    for (uint8_t i = 0; i <= 5; i++) {
      delay(1000);     // NOLINT
      App.feed_wdt();  // Feed the watchdog timer.
    }
    App.safe_reboot();
  } else {
    ESP_LOGE(TAG, "Upload failed");

    this->connection_state_.is_updating_ = false;
    this->connection_state_.ignore_is_setup_ = false;

    uint32_t baud_rate = this->parent_->get_baud_rate();
    if (baud_rate != this->original_baud_rate_) {
      ESP_LOGD(TAG, "Baud: %" PRIu32 "->%" PRIu32, baud_rate, this->original_baud_rate_);
      this->parent_->set_baud_rate(this->original_baud_rate_);
      this->parent_->load_settings();
    }
  }

  return successful;
}

// Report the byte position the display acknowledged, coalesced to one report
// per step of the file: a chunk is 4 KB, so reporting each acknowledged chunk
// of a 12 MB TFT would cost ~3000 Home Assistant events. The hub derives the
// remaining time from the reports' rate, so they must follow acknowledged
// chunks only, never bytes that were merely sent.
void Nextion::report_upload_progress_(uint32_t sent) {
  const uint32_t total = static_cast<uint32_t>(this->tft_size_);
  if (sent > total) {
    sent = total;
  }
  if (sent < this->upload_progress_next_ && sent != total) {
    return;
  }
  this->upload_progress_next_ = sent + (this->upload_progress_step_ > 0 ? this->upload_progress_step_ : 1);
  ESP_LOGV(TAG, "Progress: %" PRIu32 "/%" PRIu32, sent, total);
  this->upload_progress_callback_.call(sent, total);
}

}  // namespace esphome::nextion

#endif  // USE_NEXTION_TFT_UPLOAD
