// GENERATED CODE - DO NOT MODIFY BY HAND

part of 'powersync.dart';

// **************************************************************************
// RiverpodGenerator
// **************************************************************************

// GENERATED CODE - DO NOT MODIFY BY HAND
// ignore_for_file: type=lint, type=warning
/// Opens the PowerSync database and hands it out as a [PowerSyncConnection].

@ProviderFor(powerSyncConnection)
final powerSyncConnectionProvider = PowerSyncConnectionProvider._();

/// Opens the PowerSync database and hands it out as a [PowerSyncConnection].

final class PowerSyncConnectionProvider
    extends
        $FunctionalProvider<
          AsyncValue<PowerSyncConnection>,
          PowerSyncConnection,
          FutureOr<PowerSyncConnection>
        >
    with
        $FutureModifier<PowerSyncConnection>,
        $FutureProvider<PowerSyncConnection> {
  /// Opens the PowerSync database and hands it out as a [PowerSyncConnection].
  PowerSyncConnectionProvider._()
    : super(
        from: null,
        argument: null,
        retry: null,
        name: r'powerSyncConnectionProvider',
        isAutoDispose: false,
        dependencies: null,
        $allTransitiveDependencies: null,
      );

  @override
  String debugGetCreateSourceHash() => _$powerSyncConnectionHash();

  @$internal
  @override
  $FutureProviderElement<PowerSyncConnection> $createElement(
    $ProviderPointer pointer,
  ) => $FutureProviderElement(pointer);

  @override
  FutureOr<PowerSyncConnection> create(Ref ref) {
    return powerSyncConnection(ref);
  }
}

String _$powerSyncConnectionHash() =>
    r'5513e4b0a99153d3dd77dd7ebb0526423cb85893';

@ProviderFor(powerSyncInstance)
final powerSyncInstanceProvider = PowerSyncInstanceProvider._();

final class PowerSyncInstanceProvider
    extends
        $FunctionalProvider<
          AsyncValue<PowerSyncDatabase>,
          PowerSyncDatabase,
          FutureOr<PowerSyncDatabase>
        >
    with
        $FutureModifier<PowerSyncDatabase>,
        $FutureProvider<PowerSyncDatabase> {
  PowerSyncInstanceProvider._()
    : super(
        from: null,
        argument: null,
        retry: null,
        name: r'powerSyncInstanceProvider',
        isAutoDispose: false,
        dependencies: null,
        $allTransitiveDependencies: null,
      );

  @override
  String debugGetCreateSourceHash() => _$powerSyncInstanceHash();

  @$internal
  @override
  $FutureProviderElement<PowerSyncDatabase> $createElement(
    $ProviderPointer pointer,
  ) => $FutureProviderElement(pointer);

  @override
  FutureOr<PowerSyncDatabase> create(Ref ref) {
    return powerSyncInstance(ref);
  }
}

String _$powerSyncInstanceHash() => r'691b3eb4e31a03541313b25465d23c2dab599b0d';
