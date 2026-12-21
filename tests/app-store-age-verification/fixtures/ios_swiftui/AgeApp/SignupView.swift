import SwiftUI

struct SignupView: View {
    @State private var birthday = Date()
    @State private var confirmedAdult = false

    var body: some View {
        Form {
            Text("Dating made simple. Find your match.")
            DatePicker("Birthday", selection: $birthday, displayedComponents: .date)
            Toggle("Are you 18 or older?", isOn: $confirmedAdult)
            Link("Privacy Policy", destination: URL(string: "https://example.com/privacy")!)
        }
    }
}
