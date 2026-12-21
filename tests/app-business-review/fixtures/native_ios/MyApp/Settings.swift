import Foundation
import AppTrackingTransparency

final class Settings {
    let defaults = UserDefaults.standard

    func uptime() -> TimeInterval { ProcessInfo.processInfo.systemUptime }

    func freeSpace(at url: URL) throws -> Int64? {
        let values = try url.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey])
        return values.volumeAvailableCapacityForImportantUsage
    }

    func askTracking() { ATTrackingManager.requestTrackingAuthorization { _ in } }
}
